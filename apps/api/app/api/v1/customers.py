"""Customer CRUD. Client users see exactly one customer: their own."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.crm import Customer
from app.models.enums import AuditAction, JobStatus, UserStatus
from app.models.identity import User
from app.models.job import Job
from app.models.parcel import Parcel
from app.schemas.common import MessageResponse
from app.schemas.crm import CustomerCreate, CustomerOut, CustomerUpdate
from app.services import audit

router = APIRouter(prefix="/customers", tags=["customers"])

OPEN_STATUSES = [JobStatus.DRAFT, JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.ON_HOLD]


def _with_stats(db: DbSession, customer: Customer) -> CustomerOut:
    parcels = db.execute(
        select(func.count(Parcel.id), func.coalesce(func.sum(Parcel.area_ha), 0.0)).where(
            Parcel.customer_id == customer.id, Parcel.deleted_at.is_(None)
        )
    ).one()
    open_jobs = db.execute(
        select(func.count(Job.id)).where(
            Job.customer_id == customer.id,
            Job.status.in_(OPEN_STATUSES),
            Job.deleted_at.is_(None),
        )
    ).scalar_one()

    out = CustomerOut.model_validate(customer)
    out.parcel_count = int(parcels[0])
    out.total_area_ha = round(float(parcels[1]), 2)
    out.open_job_count = int(open_jobs)
    return out


def _get_scoped(db: DbSession, principal: CurrentUser, customer_id: uuid.UUID) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise NotFoundError("Cliente no encontrado.")
    if not principal.is_superadmin and customer.organization_id != principal.organization_id:
        raise NotFoundError("Cliente no encontrado.")
    if principal.is_client and customer.id != principal.customer_id:
        raise NotFoundError("Cliente no encontrado.")
    return customer


@router.get("", response_model=Page[CustomerOut])
def list_customers(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    is_active: bool | None = Query(None),
    province: str | None = Query(None),
) -> Page[CustomerOut]:
    principal.require(Permission.CUSTOMER_READ)

    stmt = select(Customer).where(Customer.deleted_at.is_(None))
    if not principal.is_superadmin:
        stmt = stmt.where(Customer.organization_id == principal.organization_id)
    if principal.is_client:
        stmt = stmt.where(Customer.id == principal.customer_id)
    if is_active is not None:
        stmt = stmt.where(Customer.is_active.is_(is_active))
    if province:
        stmt = stmt.where(Customer.province.ilike(f"%{province}%"))
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(
            Customer.name.ilike(like)
            | Customer.code.ilike(like)
            | Customer.tax_id.ilike(like)
            | Customer.contact_name.ilike(like)
            | Customer.email.ilike(like)
        )

    stmt = apply_sort(stmt, Customer, params.sort, "name")
    rows, total = paginate(db, stmt, params)
    return Page.build([_with_stats(db, c) for c in rows], total, params)


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, principal: CurrentUser, db: DbSession) -> CustomerOut:
    principal.require(Permission.CUSTOMER_WRITE)

    if payload.code:
        exists = db.execute(
            select(Customer).where(
                Customer.organization_id == principal.organization_id,
                Customer.code == payload.code,
                Customer.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(f"Ya existe un cliente con el código '{payload.code}'.")

    customer = Customer(**payload.model_dump(), organization_id=principal.organization_id)
    db.add(customer)
    db.flush()

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Customer",
        entity_id=customer.id,
        summary=f"Cliente creado: {customer.name}",
    )
    return _with_stats(db, customer)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> CustomerOut:
    principal.require(Permission.CUSTOMER_READ)
    return _with_stats(db, _get_scoped(db, principal, customer_id))


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: uuid.UUID, payload: CustomerUpdate, principal: CurrentUser, db: DbSession
) -> CustomerOut:
    principal.require(Permission.CUSTOMER_WRITE)
    customer = _get_scoped(db, principal, customer_id)

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(customer, k) for k in changes}
    for key, value in changes.items():
        setattr(customer, key, value)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=customer.organization_id,
        entity_type="Customer",
        entity_id=customer.id,
        summary=f"Cliente actualizado: {customer.name}",
        data=audit.diff(before, changes),
    )
    return _with_stats(db, customer)


@router.delete("/{customer_id}", response_model=MessageResponse)
def delete_customer(
    customer_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.CUSTOMER_DELETE)
    customer = _get_scoped(db, principal, customer_id)

    open_jobs = db.execute(
        select(func.count(Job.id)).where(
            Job.customer_id == customer.id,
            Job.status.in_(OPEN_STATUSES),
            Job.deleted_at.is_(None),
        )
    ).scalar_one()
    if open_jobs:
        raise ConflictError(
            f"No se puede eliminar: el cliente tiene {open_jobs} trabajo(s) abierto(s).",
            code="has_open_jobs",
        )

    customer.deleted_at = utcnow()
    customer.is_active = False
    # Detach client logins so they cannot authenticate into a removed customer.
    db.query(User).filter(User.customer_id == customer.id).update(
        {"status": UserStatus.SUSPENDED}, synchronize_session=False
    )

    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=customer.organization_id,
        entity_type="Customer",
        entity_id=customer.id,
        summary=f"Cliente eliminado: {customer.name}",
    )
    return MessageResponse(message="Cliente eliminado.")


@router.post("/{customer_id}/restore", response_model=CustomerOut)
def restore_customer(customer_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> CustomerOut:
    principal.require(Permission.CUSTOMER_WRITE)
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Cliente no encontrado.")
    if not principal.is_superadmin and customer.organization_id != principal.organization_id:
        raise NotFoundError("Cliente no encontrado.")

    customer.deleted_at = None
    customer.is_active = True
    audit.record(
        db,
        action=AuditAction.RESTORE,
        user=principal.user,
        organization_id=customer.organization_id,
        entity_type="Customer",
        entity_id=customer.id,
        summary=f"Cliente restaurado: {customer.name}",
    )
    return _with_stats(db, customer)
