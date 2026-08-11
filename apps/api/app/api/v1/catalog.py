"""Catalog CRUD: plant protection products, drone fleet, maintenance windows."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, active_only, scope_to_tenant
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.catalog import Drone, MaintenanceWindow, Product
from app.models.enums import AuditAction, DroneStatus, JobStatus
from app.models.job import Job
from app.schemas.catalog import (
    DroneCreate,
    DroneOut,
    DroneUpdate,
    MaintenanceWindowIn,
    MaintenanceWindowOut,
    ProductCreate,
    ProductOut,
    ProductUpdate,
)
from app.schemas.common import MessageResponse
from app.services import audit
from app.services.storage import get_storage

router = APIRouter(tags=["catalog"])

ACTIVE_JOB_STATUSES = [
    JobStatus.DRAFT,
    JobStatus.SCHEDULED,
    JobStatus.IN_PROGRESS,
    JobStatus.ON_HOLD,
]


# --------------------------------------------------------------------- products
def _product_out(db: DbSession, product: Product) -> ProductOut:
    out = ProductOut.model_validate(product)
    out.usage_count = int(
        db.execute(
            select(func.count(Job.id)).where(Job.product_id == product.id, Job.deleted_at.is_(None))
        ).scalar_one()
    )
    if product.sds_file_key:
        out.sds_download_url = get_storage().presign_download(
            product.sds_file_key, f"FDS-{product.commercial_name}.pdf"
        )
    return out


def _get_product(db: DbSession, principal: CurrentUser, product_id: uuid.UUID) -> Product:
    stmt = select(Product).where(Product.id == product_id)
    stmt = scope_to_tenant(stmt, Product, principal)
    stmt = active_only(stmt, Product)
    product = db.execute(stmt).scalar_one_or_none()
    if product is None:
        raise NotFoundError("Producto no encontrado.")
    return product


@router.get("/products", response_model=Page[ProductOut])
def list_products(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    is_active: bool | None = Query(None),
    crop: str | None = Query(None, description="Only products authorized for this crop"),
    aerial_only: bool = Query(False),
) -> Page[ProductOut]:
    principal.require(Permission.CATALOG_READ)

    stmt = select(Product)
    stmt = scope_to_tenant(stmt, Product, principal)
    stmt = active_only(stmt, Product)
    if is_active is not None:
        stmt = stmt.where(Product.is_active.is_(is_active))
    if aerial_only:
        stmt = stmt.where(Product.aerial_application_allowed.is_(True))
    if crop:
        stmt = stmt.where(
            Product.authorized_crops.any(crop)  # type: ignore[arg-type]
            | (func.cardinality(Product.authorized_crops) == 0)
        )
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(
            Product.commercial_name.ilike(like)
            | Product.active_ingredient.ilike(like)
            | Product.registration_number.ilike(like)
        )

    stmt = apply_sort(stmt, Product, params.sort, "commercial_name")
    rows, total = paginate(db, stmt, params)
    return Page.build([_product_out(db, p) for p in rows], total, params)


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, principal: CurrentUser, db: DbSession) -> ProductOut:
    principal.require(Permission.CATALOG_WRITE)

    if payload.registration_number:
        exists = db.execute(
            select(Product).where(
                Product.organization_id == principal.organization_id,
                Product.registration_number == payload.registration_number,
                Product.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(
                f"Ya existe un producto con el número de registro '{payload.registration_number}'."
            )

    product = Product(**payload.model_dump(), organization_id=principal.organization_id)
    db.add(product)
    db.flush()

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Product",
        entity_id=product.id,
        summary=f"Producto creado: {product.commercial_name}",
    )
    return _product_out(db, product)


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> ProductOut:
    principal.require(Permission.CATALOG_READ)
    return _product_out(db, _get_product(db, principal, product_id))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: uuid.UUID, payload: ProductUpdate, principal: CurrentUser, db: DbSession
) -> ProductOut:
    principal.require(Permission.CATALOG_WRITE)
    product = _get_product(db, principal, product_id)

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(product, k) for k in changes}
    for key, value in changes.items():
        setattr(product, key, value)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=product.organization_id,
        entity_type="Product",
        entity_id=product.id,
        summary=f"Producto actualizado: {product.commercial_name}",
        data=audit.diff(before, changes),
    )
    return _product_out(db, product)


@router.delete("/products/{product_id}", response_model=MessageResponse)
def delete_product(product_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.CATALOG_DELETE)
    product = _get_product(db, principal, product_id)

    active = db.execute(
        select(func.count(Job.id)).where(
            Job.product_id == product.id,
            Job.status.in_(ACTIVE_JOB_STATUSES),
            Job.deleted_at.is_(None),
        )
    ).scalar_one()
    if active:
        raise ConflictError(
            f"No se puede eliminar: {active} trabajo(s) activo(s) usan este producto.",
            code="product_in_use",
        )

    product.deleted_at = utcnow()
    product.is_active = False
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=product.organization_id,
        entity_type="Product",
        entity_id=product.id,
        summary=f"Producto eliminado: {product.commercial_name}",
    )
    return MessageResponse(message="Producto eliminado.")


# ----------------------------------------------------------------------- drones
def _drone_out(drone: Drone) -> DroneOut:
    out = DroneOut.model_validate(drone)
    today = date.today()
    out.maintenance_overdue = bool(drone.maintenance_due_at and drone.maintenance_due_at <= today)
    out.insurance_expired = bool(drone.insurance_expiry and drone.insurance_expiry < today)
    return out


def _get_drone(db: DbSession, principal: CurrentUser, drone_id: uuid.UUID) -> Drone:
    stmt = select(Drone).where(Drone.id == drone_id)
    stmt = scope_to_tenant(stmt, Drone, principal)
    stmt = active_only(stmt, Drone)
    drone = db.execute(stmt).scalar_one_or_none()
    if drone is None:
        raise NotFoundError("Dron no encontrado.")
    return drone


@router.get("/drones", response_model=Page[DroneOut])
def list_drones(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    drone_status: DroneStatus | None = Query(None, alias="status"),
    available_only: bool = Query(False),
) -> Page[DroneOut]:
    principal.require(Permission.CATALOG_READ)

    stmt = select(Drone)
    stmt = scope_to_tenant(stmt, Drone, principal)
    stmt = active_only(stmt, Drone)
    if drone_status:
        stmt = stmt.where(Drone.status == drone_status)
    if available_only:
        stmt = stmt.where(Drone.status == DroneStatus.AVAILABLE)
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(
            Drone.name.ilike(like) | Drone.model.ilike(like) | Drone.registration_number.ilike(like)
        )

    stmt = apply_sort(stmt, Drone, params.sort, "name")
    rows, total = paginate(db, stmt, params)
    return Page.build([_drone_out(d) for d in rows], total, params)


@router.post("/drones", response_model=DroneOut, status_code=status.HTTP_201_CREATED)
def create_drone(payload: DroneCreate, principal: CurrentUser, db: DbSession) -> DroneOut:
    principal.require(Permission.CATALOG_WRITE)

    if payload.serial_number:
        exists = db.execute(
            select(Drone).where(
                Drone.organization_id == principal.organization_id,
                Drone.serial_number == payload.serial_number,
                Drone.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(
                f"Ya existe un dron con el número de serie '{payload.serial_number}'."
            )

    drone = Drone(**payload.model_dump(), organization_id=principal.organization_id)
    db.add(drone)
    db.flush()

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Drone",
        entity_id=drone.id,
        summary=f"Dron dado de alta: {drone.name} ({drone.model})",
    )
    return _drone_out(drone)


@router.get("/drones/{drone_id}", response_model=DroneOut)
def get_drone(drone_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> DroneOut:
    principal.require(Permission.CATALOG_READ)
    return _drone_out(_get_drone(db, principal, drone_id))


@router.patch("/drones/{drone_id}", response_model=DroneOut)
def update_drone(
    drone_id: uuid.UUID, payload: DroneUpdate, principal: CurrentUser, db: DbSession
) -> DroneOut:
    principal.require(Permission.CATALOG_WRITE)
    drone = _get_drone(db, principal, drone_id)

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(drone, k) for k in changes}
    for key, value in changes.items():
        setattr(drone, key, value)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=drone.organization_id,
        entity_type="Drone",
        entity_id=drone.id,
        summary=f"Dron actualizado: {drone.name}",
        data=audit.diff(before, changes),
    )
    return _drone_out(drone)


@router.delete("/drones/{drone_id}", response_model=MessageResponse)
def delete_drone(drone_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.CATALOG_DELETE)
    drone = _get_drone(db, principal, drone_id)

    active = db.execute(
        select(func.count(Job.id)).where(
            Job.drone_id == drone.id,
            Job.status.in_(ACTIVE_JOB_STATUSES),
            Job.deleted_at.is_(None),
        )
    ).scalar_one()
    if active:
        raise ConflictError(
            f"No se puede eliminar: {active} trabajo(s) activo(s) tienen este dron asignado.",
            code="drone_in_use",
        )

    drone.deleted_at = utcnow()
    drone.status = DroneStatus.RETIRED
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=drone.organization_id,
        entity_type="Drone",
        entity_id=drone.id,
        summary=f"Dron dado de baja: {drone.name}",
    )
    return MessageResponse(message="Dron dado de baja.")


@router.post("/drones/{drone_id}/maintenance", response_model=MaintenanceWindowOut, status_code=201)
def add_maintenance_window(
    drone_id: uuid.UUID, payload: MaintenanceWindowIn, principal: CurrentUser, db: DbSession
) -> MaintenanceWindowOut:
    principal.require(Permission.CATALOG_WRITE)
    drone = _get_drone(db, principal, drone_id)

    window = MaintenanceWindow(drone_id=drone.id, **payload.model_dump())
    db.add(window)
    db.flush()
    return MaintenanceWindowOut.model_validate(window)


@router.get("/drones/{drone_id}/maintenance", response_model=list[MaintenanceWindowOut])
def list_maintenance_windows(
    drone_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> list[MaintenanceWindowOut]:
    principal.require(Permission.CATALOG_READ)
    drone = _get_drone(db, principal, drone_id)
    rows = (
        db.execute(
            select(MaintenanceWindow)
            .where(MaintenanceWindow.drone_id == drone.id)
            .order_by(MaintenanceWindow.starts_at)
        )
        .scalars()
        .all()
    )
    return [MaintenanceWindowOut.model_validate(w) for w in rows]


@router.delete("/drones/{drone_id}/maintenance/{window_id}", response_model=MessageResponse)
def delete_maintenance_window(
    drone_id: uuid.UUID, window_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.CATALOG_WRITE)
    _get_drone(db, principal, drone_id)
    window = db.get(MaintenanceWindow, window_id)
    if window is None or window.drone_id != drone_id:
        raise NotFoundError("Ventana de mantenimiento no encontrada.")
    db.delete(window)
    return MessageResponse(message="Ventana de mantenimiento eliminada.")
