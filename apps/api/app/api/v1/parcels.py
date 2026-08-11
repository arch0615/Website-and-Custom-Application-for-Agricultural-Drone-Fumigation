"""Parcel CRUD: draw, import, edit geometry, zones, attachments, export."""

from __future__ import annotations

import contextlib
import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, active_only, scope_to_tenant
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.crm import Customer
from app.models.enums import AuditAction, ImportStatus, JobStatus, ParcelStatus
from app.models.job import Job
from app.models.parcel import (
    ImportJob,
    Parcel,
    ParcelAttachment,
    ParcelGeometryHistory,
    ParcelZone,
)
from app.models.prescription import PrescriptionMap
from app.schemas.common import BulkResult, MessageResponse
from app.schemas.parcel import (
    ImportFeaturePreview,
    ParcelAttachmentIn,
    ParcelAttachmentOut,
    ParcelBulkRequest,
    ParcelCreate,
    ParcelGeometryUpdate,
    ParcelImportCommitRequest,
    ParcelImportPreviewRequest,
    ParcelImportPreviewResponse,
    ParcelOut,
    ParcelSummary,
    ParcelUpdate,
    ParcelZoneIn,
    ParcelZoneOut,
)
from app.services import audit, compliance, exports, geo
from app.services.storage import get_storage

router = APIRouter(prefix="/parcels", tags=["parcels"])

OPEN_JOB_STATUSES = [JobStatus.DRAFT, JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.ON_HOLD]

# Import field mapping: source attribute -> parcel column.
MAPPABLE_FIELDS = [
    "name", "code", "crop_type", "crop_variety", "cadastral_ref",
    "municipality", "province", "owner_name", "notes",
]  # fmt: skip

FIELD_SYNONYMS: dict[str, list[str]] = {
    "name": ["name", "nombre", "parcela", "titulo", "label", "denominacion"],
    "code": ["code", "codigo", "cod", "ref", "id"],
    "crop_type": ["crop", "cultivo", "crop_type", "tipo_cultivo"],
    "crop_variety": ["variety", "variedad"],
    "cadastral_ref": ["cadastral", "catastro", "sigpac", "refcat", "recinto"],
    "municipality": ["municipality", "municipio", "localidad"],
    "province": ["province", "provincia"],
    "owner_name": ["owner", "titular", "propietario"],
    "notes": ["notes", "notas", "observaciones", "descripcion"],
}


def _rows_to_dict(rows: Any) -> dict[Any, Any]:
    """SQLAlchemy Rows behave as tuples; make the conversion explicit for typing."""
    return {row[0]: row[1] for row in rows}


# --------------------------------------------------------------- serialization
def _centroid_coords(parcel: Parcel) -> list[float] | None:
    point = geo.from_db(parcel.centroid)
    return [point.x, point.y] if point is not None else None


def _summary(parcel: Parcel, customer_names: dict[uuid.UUID, str]) -> ParcelSummary:
    out = ParcelSummary.model_validate(parcel)
    out.centroid = _centroid_coords(parcel)
    out.customer_name = customer_names.get(parcel.customer_id) if parcel.customer_id else None
    return out


def _detail(db: DbSession, parcel: Parcel) -> ParcelOut:
    geometry = geo.from_db(parcel.geometry)
    out = ParcelOut.model_validate(parcel)
    out.geometry = geo.to_geojson(parcel.geometry)
    out.centroid = _centroid_coords(parcel)
    out.bbox = geo.bbox_of(geometry) if geometry else None
    out.perimeter_m = geo.perimeter_metres(geometry) if geometry else None
    sprayable, _ = compliance.sprayable_area_ha(db, parcel)
    out.sprayable_area_ha = sprayable

    if parcel.customer_id:
        customer = db.get(Customer, parcel.customer_id)
        out.customer_name = customer.name if customer else None

    out.zones = [
        ParcelZoneOut(
            id=z.id,
            kind=z.kind,
            name=z.name,
            geometry=geo.to_geojson(z.geometry),
            area_ha=z.area_ha,
            buffer_distance_m=z.buffer_distance_m,
            reason=z.reason,
            notes=z.notes,
        )
        for z in parcel.zones
    ]
    out.attachment_count = len(parcel.attachments)
    out.prescription_count = int(
        db.execute(
            select(func.count(PrescriptionMap.id)).where(
                PrescriptionMap.parcel_id == parcel.id, PrescriptionMap.deleted_at.is_(None)
            )
        ).scalar_one()
    )
    out.job_count = int(
        db.execute(
            select(func.count(Job.id)).where(Job.parcel_id == parcel.id, Job.deleted_at.is_(None))
        ).scalar_one()
    )
    return out


def _get_scoped(db: DbSession, principal: CurrentUser, parcel_id: uuid.UUID) -> Parcel:
    stmt = (
        select(Parcel)
        .where(Parcel.id == parcel_id)
        .options(selectinload(Parcel.zones), selectinload(Parcel.attachments))
    )
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel)
    parcel = db.execute(stmt).scalar_one_or_none()
    if parcel is None:
        raise NotFoundError("Parcela no encontrada.")
    return parcel


def _apply_zones(db: DbSession, parcel: Parcel, zones: list[ParcelZoneIn]) -> None:
    """Zones come either as an explicit polygon or as an inward setback distance."""
    parcel_geom = geo.from_db(parcel.geometry)
    for spec in zones:
        if spec.geometry is not None:
            polygon = geo.validate_polygon(spec.geometry.to_dict())
        else:
            # A buffer distance means "keep this many metres clear of the edge".
            if parcel_geom is None:
                continue
            shrunk = geo.buffer_metres(parcel_geom, -abs(spec.buffer_distance_m or 0))
            polygon = parcel_geom.difference(shrunk)
            if polygon.is_empty:
                raise ValidationError(
                    f"El retranqueo de {spec.buffer_distance_m} m consume toda la parcela.",
                    code="buffer_too_large",
                )
            if polygon.geom_type == "MultiPolygon":
                polygon = max(polygon.geoms, key=lambda g: g.area)

        db.add(
            ParcelZone(
                parcel_id=parcel.id,
                kind=spec.kind,
                name=spec.name,
                geometry=geo.to_db(polygon),
                area_ha=geo.area_hectares(polygon),
                buffer_distance_m=spec.buffer_distance_m,
                reason=spec.reason,
                notes=spec.notes,
            )
        )


# ------------------------------------------------------------------------ list
@router.get("", response_model=Page[ParcelSummary])
def list_parcels(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    customer_id: uuid.UUID | None = Query(None),
    crop_type: str | None = Query(None),
    municipality: str | None = Query(None),
    province: str | None = Query(None),
    parcel_status: ParcelStatus | None = Query(None, alias="status"),
    min_area: float | None = Query(None, ge=0),
    max_area: float | None = Query(None, ge=0),
    tag: str | None = Query(None),
    has_open_job: bool | None = Query(None),
    bbox: str | None = Query(None, description="minLon,minLat,maxLon,maxLat — map viewport"),
    include_deleted: bool = Query(False),
) -> Page[ParcelSummary]:
    principal.require(Permission.PARCEL_READ)

    stmt = select(Parcel)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel, include_deleted)

    if customer_id:
        stmt = stmt.where(Parcel.customer_id == customer_id)
    if crop_type:
        stmt = stmt.where(Parcel.crop_type.ilike(f"%{crop_type}%"))
    if municipality:
        stmt = stmt.where(Parcel.municipality.ilike(f"%{municipality}%"))
    if province:
        stmt = stmt.where(Parcel.province.ilike(f"%{province}%"))
    if parcel_status:
        stmt = stmt.where(Parcel.status == parcel_status)
    if min_area is not None:
        stmt = stmt.where(Parcel.area_ha >= min_area)
    if max_area is not None:
        stmt = stmt.where(Parcel.area_ha <= max_area)
    if tag:
        stmt = stmt.where(Parcel.tags.any(tag))  # type: ignore[arg-type]
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(
            Parcel.name.ilike(like)
            | Parcel.code.ilike(like)
            | Parcel.cadastral_ref.ilike(like)
            | Parcel.owner_name.ilike(like)
            | Parcel.municipality.ilike(like)
        )
    if bbox:
        # Only fetch what the map viewport can actually show.
        try:
            min_lon, min_lat, max_lon, max_lat = (float(v) for v in bbox.split(","))
        except ValueError as exc:
            raise ValidationError(
                "El parámetro bbox debe ser 'minLon,minLat,maxLon,maxLat'."
            ) from exc
        stmt = stmt.where(
            func.ST_Intersects(
                Parcel.geometry, func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326)
            )
        )
    if has_open_job is not None:
        subquery = select(Job.parcel_id).where(
            Job.status.in_(OPEN_JOB_STATUSES), Job.deleted_at.is_(None)
        )
        stmt = stmt.where(Parcel.id.in_(subquery) if has_open_job else Parcel.id.not_in(subquery))

    stmt = apply_sort(stmt, Parcel, params.sort, "name")
    rows, total = paginate(db, stmt, params)

    customer_ids = {p.customer_id for p in rows if p.customer_id}
    names: dict[uuid.UUID, str] = {}
    if customer_ids:
        names = {
            c.id: c.name
            for c in db.execute(select(Customer).where(Customer.id.in_(customer_ids)))
            .scalars()
            .all()
        }

    items = [_summary(p, names) for p in rows]

    # Open-job counts and last activity, in one round trip rather than per row.
    if rows:
        parcel_ids = [p.id for p in rows]
        counts: dict[uuid.UUID, int] = _rows_to_dict(
            db.execute(
                select(Job.parcel_id, func.count(Job.id))
                .where(
                    Job.parcel_id.in_(parcel_ids),
                    Job.status.in_(OPEN_JOB_STATUSES),
                    Job.deleted_at.is_(None),
                )
                .group_by(Job.parcel_id)
            ).all()
        )
        last_jobs: dict[uuid.UUID, datetime] = _rows_to_dict(
            db.execute(
                select(Job.parcel_id, func.max(Job.created_at))
                .where(Job.parcel_id.in_(parcel_ids), Job.deleted_at.is_(None))
                .group_by(Job.parcel_id)
            ).all()
        )
        for item in items:
            item.open_job_count = int(counts.get(item.id, 0))
            item.last_job_at = last_jobs.get(item.id)

    return Page.build(items, total, params)


@router.get("/map", response_model=dict)
def parcels_geojson(
    principal: CurrentUser,
    db: DbSession,
    customer_id: uuid.UUID | None = Query(None),
    simplify: float = Query(0.0, ge=0, le=0.01, description="Douglas-Peucker tolerance in degrees"),
) -> dict[str, Any]:
    """All parcels as a FeatureCollection for the map view."""
    principal.require(Permission.PARCEL_READ)

    stmt = select(Parcel)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel)
    if customer_id:
        stmt = stmt.where(Parcel.customer_id == customer_id)

    parcels = db.execute(stmt).scalars().all()
    collection = exports.parcels_to_geojson(list(parcels))

    if simplify > 0:
        for feature in collection["features"]:
            from shapely.geometry import mapping, shape

            geom = shape(feature["geometry"]).simplify(simplify, preserve_topology=True)
            feature["geometry"] = mapping(geom)

    return collection


# ---------------------------------------------------------------------- create
@router.post("", response_model=ParcelOut, status_code=status.HTTP_201_CREATED)
def create_parcel(payload: ParcelCreate, principal: CurrentUser, db: DbSession) -> ParcelOut:
    principal.require(Permission.PARCEL_WRITE)

    polygon = geo.validate_polygon(payload.geometry.to_dict())
    area = geo.area_hectares(polygon)

    if payload.code:
        exists = db.execute(
            select(Parcel).where(
                Parcel.organization_id == principal.organization_id,
                Parcel.code == payload.code,
                Parcel.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(f"Ya existe una parcela con el código '{payload.code}'.")

    parcel = Parcel(
        **payload.model_dump(exclude={"geometry", "zones"}),
        organization_id=principal.organization_id,
        geometry=geo.to_db(polygon),
        centroid=geo.centroid_of(polygon),
        area_ha=area,
        created_by_id=principal.id,
        updated_by_id=principal.id,
    )
    db.add(parcel)
    db.flush()

    if payload.zones:
        _apply_zones(db, parcel, payload.zones)

    # Overlap with an existing parcel is a warning, not an error: adjacent plots
    # legitimately share boundaries and imports often carry small slivers.
    overlaps = (
        db.execute(
            select(Parcel.name)
            .where(
                Parcel.organization_id == principal.organization_id,
                Parcel.id != parcel.id,
                Parcel.deleted_at.is_(None),
                func.ST_Overlaps(Parcel.geometry, parcel.geometry),
            )
            .limit(5)
        )
        .scalars()
        .all()
    )

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Parcel",
        entity_id=parcel.id,
        summary=f"Parcela creada: {parcel.name} ({area} ha)",
        data={"overlaps": list(overlaps)} if overlaps else {},
    )

    db.flush()
    db.refresh(parcel)
    return _detail(db, parcel)


# ---------------------------------------------------------------------- export
@router.get("/export")
def export_parcels(
    principal: CurrentUser,
    db: DbSession,
    export_format: str = Query("geojson", alias="format", pattern="^(geojson|kml|csv)$"),
    customer_id: uuid.UUID | None = Query(None),
) -> Response:
    principal.require(Permission.PARCEL_READ)

    stmt = select(Parcel)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel)
    if customer_id:
        stmt = stmt.where(Parcel.customer_id == customer_id)
    parcels = list(db.execute(stmt).scalars().all())

    stamp = datetime.now().strftime("%Y%m%d")

    if export_format == "geojson":
        body = json.dumps(exports.parcels_to_geojson(parcels), ensure_ascii=False)
        return Response(
            body,
            media_type="application/geo+json",
            headers={"Content-Disposition": f'attachment; filename="parcelas-{stamp}.geojson"'},
        )

    if export_format == "kml":
        placemarks = []
        for parcel in parcels:
            polygon = geo.from_db(parcel.geometry)
            if polygon is not None:
                placemarks.append(
                    geo.polygon_to_kml(polygon, parcel.name, f"{parcel.area_ha} ha")
                    .split("<Document>")[1]
                    .split("</Document>")[0]
                )
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            + "".join(placemarks)
            + "</Document></kml>"
        )
        return Response(
            body,
            media_type="application/vnd.google-earth.kml+xml",
            headers={"Content-Disposition": f'attachment; filename="parcelas-{stamp}.kml"'},
        )

    customer_names: dict[uuid.UUID, str] = {}
    ids = {p.customer_id for p in parcels if p.customer_id}
    if ids:
        customer_names = {
            c.id: c.name
            for c in db.execute(select(Customer).where(Customer.id.in_(ids))).scalars().all()
        }
    rows = [
        exports.parcel_row(p, customer_names.get(p.customer_id) if p.customer_id else None)
        for p in parcels
    ]
    body = exports.to_csv(rows, exports.PARCEL_COLUMNS)
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="parcelas-{stamp}.csv"'},
    )


# ------------------------------------------------------------------------ read
@router.get("/{parcel_id}", response_model=ParcelOut)
def get_parcel(parcel_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> ParcelOut:
    principal.require(Permission.PARCEL_READ)
    return _detail(db, _get_scoped(db, principal, parcel_id))


# ---------------------------------------------------------------------- update
@router.patch("/{parcel_id}", response_model=ParcelOut)
def update_parcel(
    parcel_id: uuid.UUID, payload: ParcelUpdate, principal: CurrentUser, db: DbSession
) -> ParcelOut:
    principal.require(Permission.PARCEL_WRITE)
    parcel = _get_scoped(db, principal, parcel_id)

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(parcel, k) for k in changes}
    for key, value in changes.items():
        setattr(parcel, key, value)
    parcel.updated_by_id = principal.id

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="Parcel",
        entity_id=parcel.id,
        summary=f"Parcela actualizada: {parcel.name}",
        data=audit.diff(before, changes),
    )
    return _detail(db, parcel)


@router.put("/{parcel_id}/geometry", response_model=ParcelOut)
def update_geometry(
    parcel_id: uuid.UUID, payload: ParcelGeometryUpdate, principal: CurrentUser, db: DbSession
) -> ParcelOut:
    """Replace the boundary. The previous shape is archived so completed jobs
    keep referencing the geometry that was actually treated."""
    principal.require(Permission.PARCEL_WRITE)
    parcel = _get_scoped(db, principal, parcel_id)

    polygon = geo.validate_polygon(payload.geometry.to_dict())
    new_area = geo.area_hectares(polygon)

    open_jobs = int(
        db.execute(
            select(func.count(Job.id)).where(
                Job.parcel_id == parcel.id,
                Job.status.in_([JobStatus.IN_PROGRESS]),
                Job.deleted_at.is_(None),
            )
        ).scalar_one()
    )
    if open_jobs:
        raise ConflictError(
            "No se puede modificar el contorno mientras hay un trabajo en ejecución.",
            code="job_in_progress",
        )

    db.add(
        ParcelGeometryHistory(
            parcel_id=parcel.id,
            version=parcel.geometry_version,
            geometry=parcel.geometry,
            area_ha=parcel.area_ha,
            replaced_at=utcnow(),
            replaced_by_id=principal.id,
        )
    )

    previous_area = parcel.area_ha
    parcel.geometry = geo.to_db(polygon)
    parcel.centroid = geo.centroid_of(polygon)
    parcel.area_ha = new_area
    parcel.geometry_version += 1
    parcel.updated_by_id = principal.id

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="Parcel",
        entity_id=parcel.id,
        summary=(
            f"Contorno modificado (v{parcel.geometry_version}): {previous_area} ha → {new_area} ha"
        ),
        data={"reason": payload.reason, "previous_area_ha": previous_area},
    )
    db.flush()
    db.refresh(parcel)
    return _detail(db, parcel)


# ---------------------------------------------------------------------- delete
@router.delete("/{parcel_id}", response_model=MessageResponse)
def delete_parcel(parcel_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.PARCEL_DELETE)
    parcel = _get_scoped(db, principal, parcel_id)

    open_jobs = int(
        db.execute(
            select(func.count(Job.id)).where(
                Job.parcel_id == parcel.id,
                Job.status.in_(OPEN_JOB_STATUSES),
                Job.deleted_at.is_(None),
            )
        ).scalar_one()
    )
    if open_jobs:
        raise ConflictError(
            f"No se puede eliminar: la parcela tiene {open_jobs} trabajo(s) activo(s). "
            "Cancele o complete los trabajos primero.",
            code="has_open_jobs",
            details={"open_jobs": open_jobs},
        )

    parcel.deleted_at = utcnow()
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="Parcel",
        entity_id=parcel.id,
        summary=f"Parcela eliminada: {parcel.name}",
    )
    return MessageResponse(message="Parcela enviada a la papelera. Puede restaurarla en 30 días.")


@router.post("/{parcel_id}/restore", response_model=ParcelOut)
def restore_parcel(parcel_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> ParcelOut:
    principal.require(Permission.PARCEL_WRITE)
    stmt = select(Parcel).where(Parcel.id == parcel_id)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    parcel = db.execute(stmt).scalar_one_or_none()
    if parcel is None:
        raise NotFoundError("Parcela no encontrada.")

    parcel.deleted_at = None
    audit.record(
        db,
        action=AuditAction.RESTORE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="Parcel",
        entity_id=parcel.id,
        summary=f"Parcela restaurada: {parcel.name}",
    )
    db.flush()
    db.refresh(parcel)
    return _detail(db, parcel)


@router.post(
    "/{parcel_id}/duplicate", response_model=ParcelOut, status_code=status.HTTP_201_CREATED
)
def duplicate_parcel(parcel_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> ParcelOut:
    principal.require(Permission.PARCEL_WRITE)
    source = _get_scoped(db, principal, parcel_id)

    clone = Parcel(
        organization_id=source.organization_id,
        customer_id=source.customer_id,
        name=f"{source.name} (copia)",
        geometry=source.geometry,
        centroid=source.centroid,
        area_ha=source.area_ha,
        crop_type=source.crop_type,
        crop_variety=source.crop_variety,
        irrigation_type=source.irrigation_type,
        municipality=source.municipality,
        province=source.province,
        owner_name=source.owner_name,
        tags=list(source.tags or []),
        notes=source.notes,
        created_by_id=principal.id,
        updated_by_id=principal.id,
    )
    db.add(clone)
    db.flush()
    db.refresh(clone)
    return _detail(db, clone)


# ----------------------------------------------------------------------- zones
@router.post("/{parcel_id}/zones", response_model=list[ParcelZoneOut], status_code=201)
def add_zones(
    parcel_id: uuid.UUID, payload: list[ParcelZoneIn], principal: CurrentUser, db: DbSession
) -> list[ParcelZoneOut]:
    principal.require(Permission.PARCEL_WRITE)
    parcel = _get_scoped(db, principal, parcel_id)
    _apply_zones(db, parcel, payload)
    db.flush()
    db.refresh(parcel)
    return [
        ParcelZoneOut(
            id=z.id,
            kind=z.kind,
            name=z.name,
            geometry=geo.to_geojson(z.geometry),
            area_ha=z.area_ha,
            buffer_distance_m=z.buffer_distance_m,
            reason=z.reason,
            notes=z.notes,
        )
        for z in parcel.zones
    ]


@router.delete("/{parcel_id}/zones/{zone_id}", response_model=MessageResponse)
def delete_zone(
    parcel_id: uuid.UUID, zone_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.PARCEL_WRITE)
    _get_scoped(db, principal, parcel_id)
    zone = db.get(ParcelZone, zone_id)
    if zone is None or zone.parcel_id != parcel_id:
        raise NotFoundError("Zona no encontrada.")
    db.delete(zone)
    return MessageResponse(message="Zona eliminada.")


# ----------------------------------------------------------------- attachments
@router.post("/{parcel_id}/attachments", response_model=ParcelAttachmentOut, status_code=201)
def add_attachment(
    parcel_id: uuid.UUID, payload: ParcelAttachmentIn, principal: CurrentUser, db: DbSession
) -> ParcelAttachmentOut:
    principal.require(Permission.PARCEL_WRITE)
    parcel = _get_scoped(db, principal, parcel_id)

    attachment = ParcelAttachment(
        parcel_id=parcel.id,
        **payload.model_dump(),
        uploaded_by_id=principal.id,
        created_at=utcnow(),
    )
    db.add(attachment)
    db.flush()

    out = ParcelAttachmentOut.model_validate(attachment)
    out.download_url = get_storage().presign_download(attachment.file_key, attachment.filename)
    return out


@router.get("/{parcel_id}/attachments", response_model=list[ParcelAttachmentOut])
def list_attachments(
    parcel_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> list[ParcelAttachmentOut]:
    principal.require(Permission.PARCEL_READ)
    parcel = _get_scoped(db, principal, parcel_id)
    storage = get_storage()
    result = []
    for attachment in parcel.attachments:
        out = ParcelAttachmentOut.model_validate(attachment)
        out.download_url = storage.presign_download(attachment.file_key, attachment.filename)
        result.append(out)
    return result


@router.delete("/{parcel_id}/attachments/{attachment_id}", response_model=MessageResponse)
def delete_attachment(
    parcel_id: uuid.UUID, attachment_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.PARCEL_WRITE)
    _get_scoped(db, principal, parcel_id)
    attachment = db.get(ParcelAttachment, attachment_id)
    if attachment is None or attachment.parcel_id != parcel_id:
        raise NotFoundError("Archivo no encontrado.")
    # An orphaned blob is swept separately; it must not block the delete.
    with contextlib.suppress(Exception):
        get_storage().delete_object(attachment.file_key)
    db.delete(attachment)
    return MessageResponse(message="Archivo eliminado.")


# ---------------------------------------------------------------------- import
@router.post("/import/preview", response_model=ParcelImportPreviewResponse)
def preview_import(
    payload: ParcelImportPreviewRequest, principal: CurrentUser, db: DbSession
) -> ParcelImportPreviewResponse:
    """Parse an uploaded file and show what would be created, before committing."""
    principal.require(Permission.PARCEL_IMPORT)

    raw = get_storage().get_object(payload.file_key)
    features = geo.read_features(raw, payload.filename)
    if not features:
        raise ValidationError("El archivo no contiene geometrías.", code="no_features")

    available: set[str] = set()
    previews: list[ImportFeaturePreview] = []

    for index, feature in enumerate(features[:500]):
        properties = feature.get("properties") or {}
        available.update(str(k) for k in properties)
        try:
            polygon = geo.validate_polygon(feature.get("geometry") or {})
        except Exception as exc:
            previews.append(
                ImportFeaturePreview(
                    index=index,
                    name=str(properties.get("name") or f"Parcela {index + 1}"),
                    area_ha=0.0,
                    properties=properties,
                    geometry=feature.get("geometry") or {},
                    valid=False,
                    error=str(exc),
                )
            )
            continue

        overlaps = db.execute(
            select(func.count(Parcel.id)).where(
                Parcel.organization_id == principal.organization_id,
                Parcel.deleted_at.is_(None),
                func.ST_Intersects(Parcel.geometry, geo.to_db(polygon)),
            )
        ).scalar_one()

        previews.append(
            ImportFeaturePreview(
                index=index,
                name=str(
                    properties.get("name") or properties.get("nombre") or f"Parcela {index + 1}"
                ),
                area_ha=geo.area_hectares(polygon),
                properties=properties,
                geometry=geo.to_geojson(polygon) or {},
                valid=True,
                overlaps_existing=bool(overlaps),
            )
        )

    suggested = _suggest_mapping(available)
    valid_count = sum(1 for p in previews if p.valid)

    return ParcelImportPreviewResponse(
        total=len(features),
        valid_count=valid_count,
        invalid_count=len(previews) - valid_count,
        available_fields=sorted(available),
        suggested_mapping=suggested,
        features=previews,
    )


def _suggest_mapping(available: set[str]) -> dict[str, str]:
    lowered = {a.lower(): a for a in available}
    mapping: dict[str, str] = {}
    for target, synonyms in FIELD_SYNONYMS.items():
        for synonym in synonyms:
            if synonym in lowered:
                mapping[target] = lowered[synonym]
                break
    return mapping


@router.post("/import/commit", response_model=dict, status_code=status.HTTP_201_CREATED)
def commit_import(
    payload: ParcelImportCommitRequest, principal: CurrentUser, db: DbSession
) -> dict[str, Any]:
    principal.require(Permission.PARCEL_IMPORT)

    raw = get_storage().get_object(payload.file_key)
    features = geo.read_features(raw, payload.filename)

    import_job = ImportJob(
        organization_id=principal.organization_id,
        entity="parcel",
        file_key=payload.file_key,
        filename=payload.filename,
        total_features=len(features),
        field_mapping=payload.field_mapping,
        created_by_id=principal.id,
    )
    db.add(import_job)
    db.flush()

    accepted = set(payload.accepted_indexes) if payload.accepted_indexes is not None else None
    created = skipped = failed = 0
    errors: list[dict[str, str]] = []

    for index, feature in enumerate(features):
        if accepted is not None and index not in accepted:
            skipped += 1
            continue

        properties = feature.get("properties") or {}
        try:
            polygon = geo.validate_polygon(feature.get("geometry") or {})
        except Exception as exc:
            failed += 1
            errors.append({"index": str(index), "error": str(exc)})
            continue

        if payload.skip_overlapping:
            overlapping = db.execute(
                select(func.count(Parcel.id)).where(
                    Parcel.organization_id == principal.organization_id,
                    Parcel.deleted_at.is_(None),
                    func.ST_Overlaps(Parcel.geometry, geo.to_db(polygon)),
                )
            ).scalar_one()
            if overlapping:
                skipped += 1
                continue

        values = {
            target: str(properties.get(source))[:200]
            for target, source in payload.field_mapping.items()
            if target in MAPPABLE_FIELDS and properties.get(source) is not None
        }
        name = values.pop("name", None) or f"Parcela importada {index + 1}"

        parcel = Parcel(
            organization_id=principal.organization_id,
            customer_id=payload.customer_id,
            name=name,
            geometry=geo.to_db(polygon),
            centroid=geo.centroid_of(polygon),
            area_ha=geo.area_hectares(polygon),
            created_by_id=principal.id,
            updated_by_id=principal.id,
            **values,
        )
        if payload.default_crop_type and not parcel.crop_type:
            parcel.crop_type = payload.default_crop_type
        db.add(parcel)
        created += 1

    import_job.created_count = created
    import_job.skipped_count = skipped
    import_job.failed_count = failed
    import_job.status = ImportStatus.COMPLETED
    import_job.report = {"errors": errors[:100]}

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="ImportJob",
        entity_id=import_job.id,
        summary=(
            f"Importación de parcelas: {created} creadas, {skipped} omitidas, {failed} con error"
        ),
    )

    return {
        "import_id": str(import_job.id),
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "errors": errors[:100],
    }


@router.get("/{parcel_id}/export")
def export_parcel(
    parcel_id: uuid.UUID,
    principal: CurrentUser,
    db: DbSession,
    export_format: str = Query("geojson", alias="format", pattern="^(geojson|kml)$"),
) -> Response:
    principal.require(Permission.PARCEL_READ)
    parcel = _get_scoped(db, principal, parcel_id)
    polygon = geo.from_db(parcel.geometry)
    if polygon is None:
        raise NotFoundError("La parcela no tiene geometría.")

    if export_format == "kml":
        body = geo.polygon_to_kml(polygon, parcel.name, f"{parcel.area_ha} ha")
        media, ext = "application/vnd.google-earth.kml+xml", "kml"
    else:
        body = json.dumps(exports.parcels_to_geojson([parcel]), ensure_ascii=False)
        media, ext = "application/geo+json", "geojson"

    safe_name = "".join(c for c in parcel.name if c.isalnum() or c in " -_").strip() or "parcela"
    return Response(
        body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.{ext}"'},
    )


# ------------------------------------------------------------------------ bulk
@router.post("/bulk", response_model=BulkResult)
def bulk_action(payload: ParcelBulkRequest, principal: CurrentUser, db: DbSession) -> BulkResult:
    principal.require(Permission.PARCEL_WRITE)
    if payload.action in ("delete",):
        principal.require(Permission.PARCEL_DELETE)

    succeeded = 0
    errors: list[dict[str, str]] = []

    for parcel_id in payload.ids:
        try:
            stmt = select(Parcel).where(Parcel.id == parcel_id)
            stmt = scope_to_tenant(stmt, Parcel, principal)
            parcel = db.execute(stmt).scalar_one_or_none()
            if parcel is None:
                raise NotFoundError("Parcela no encontrada.")

            if payload.action == "delete":
                open_jobs = db.execute(
                    select(func.count(Job.id)).where(
                        Job.parcel_id == parcel.id,
                        Job.status.in_(OPEN_JOB_STATUSES),
                        Job.deleted_at.is_(None),
                    )
                ).scalar_one()
                if open_jobs:
                    raise ConflictError("Tiene trabajos activos.")
                parcel.deleted_at = utcnow()
            elif payload.action == "restore":
                parcel.deleted_at = None
            elif payload.action == "archive":
                parcel.status = ParcelStatus.ARCHIVED
            elif payload.action == "activate":
                parcel.status = ParcelStatus.ACTIVE
            elif payload.action == "set_crop":
                parcel.crop_type = payload.crop_type
            elif payload.action == "set_customer":
                parcel.customer_id = payload.customer_id
            elif payload.action == "add_tag" and payload.tag:
                tags = list(parcel.tags or [])
                if payload.tag not in tags:
                    tags.append(payload.tag)
                parcel.tags = tags

            succeeded += 1
        except Exception as exc:
            errors.append({"id": str(parcel_id), "error": str(exc)})

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Parcel",
        summary=f"Acción masiva '{payload.action}' sobre {succeeded} parcela(s)",
    )

    return BulkResult(
        requested=len(payload.ids),
        succeeded=succeeded,
        failed=len(errors),
        errors=errors,
    )
