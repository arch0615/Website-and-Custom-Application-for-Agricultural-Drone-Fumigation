"""Prescription maps: ingest, manual authoring, versioning, compare, export."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, active_only, scope_to_tenant
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.enums import (
    AuditAction,
    JobStatus,
    PrescriptionSourceFormat,
    PrescriptionStatus,
)
from app.models.job import Job
from app.models.parcel import Parcel
from app.models.prescription import PrescriptionMap, PrescriptionZone
from app.schemas.common import MessageResponse
from app.schemas.prescription import (
    PrescriptionCompareResponse,
    PrescriptionManualCreate,
    PrescriptionOut,
    PrescriptionPreviewResponse,
    PrescriptionSummary,
    PrescriptionUpdate,
    PrescriptionUploadRequest,
    PrescriptionZoneOut,
    PrescriptionZoneRateUpdate,
)
from app.services import audit, geo, prescription_parser
from app.services.storage import get_storage

router = APIRouter(tags=["prescriptions"])

HISTOGRAM_BINS = 8


# --------------------------------------------------------------- serialization
def _histogram(zones: list[PrescriptionZone]) -> list[dict[str, Any]]:
    """Area-weighted rate distribution — what the rate legend renders from."""
    if not zones:
        return []
    rates = [z.rate for z in zones]
    low, high = min(rates), max(rates)
    if low == high:
        return [
            {
                "from": low,
                "to": high,
                "area_ha": round(sum(z.area_ha for z in zones), 3),
                "count": len(zones),
            }
        ]

    width = (high - low) / HISTOGRAM_BINS
    bins: list[dict[str, Any]] = [
        {
            "from": round(low + i * width, 3),
            "to": round(low + (i + 1) * width, 3),
            "area_ha": 0.0,
            "count": 0,
        }
        for i in range(HISTOGRAM_BINS)
    ]
    for zone in zones:
        index = min(int((zone.rate - low) / width), HISTOGRAM_BINS - 1)
        bucket = bins[index]
        bucket["area_ha"] = round(float(bucket["area_ha"]) + zone.area_ha, 3)
        bucket["count"] = int(bucket["count"]) + 1
    return bins


def _summary(db: DbSession, prescription: PrescriptionMap) -> PrescriptionSummary:
    out = PrescriptionSummary.model_validate(prescription)
    parcel = db.get(Parcel, prescription.parcel_id)
    out.parcel_name = parcel.name if parcel else None
    return out


def _detail(db: DbSession, prescription: PrescriptionMap) -> PrescriptionOut:
    out = PrescriptionOut.model_validate(prescription)
    parcel = db.get(Parcel, prescription.parcel_id)
    out.parcel_name = parcel.name if parcel else None
    out.zones = [
        PrescriptionZoneOut(
            id=z.id,
            zone_index=z.zone_index,
            label=z.label,
            geometry=geo.to_geojson(z.geometry),
            rate=z.rate,
            area_ha=z.area_ha,
            volume=z.volume,
            product_id=z.product_id,
        )
        for z in prescription.zones
    ]
    out.histogram = _histogram(list(prescription.zones))
    out.job_count = int(
        db.execute(
            select(func.count(Job.id)).where(
                Job.prescription_map_id == prescription.id, Job.deleted_at.is_(None)
            )
        ).scalar_one()
    )
    return out


def _get_scoped(
    db: DbSession, principal: CurrentUser, prescription_id: uuid.UUID
) -> PrescriptionMap:
    stmt = (
        select(PrescriptionMap)
        .where(PrescriptionMap.id == prescription_id)
        .options(selectinload(PrescriptionMap.zones))
    )
    stmt = scope_to_tenant(stmt, PrescriptionMap, principal)
    stmt = active_only(stmt, PrescriptionMap)
    prescription = db.execute(stmt).scalar_one_or_none()
    if prescription is None:
        raise NotFoundError("Mapa de prescripción no encontrado.")

    # PrescriptionMap has no customer_id, so client scoping happens via the parcel.
    if principal.is_client:
        parcel = db.get(Parcel, prescription.parcel_id)
        if parcel is None or parcel.customer_id != principal.customer_id:
            raise NotFoundError("Mapa de prescripción no encontrado.")
    return prescription


def _get_parcel(db: DbSession, principal: CurrentUser, parcel_id: uuid.UUID) -> Parcel:
    stmt = select(Parcel).where(Parcel.id == parcel_id)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel)
    parcel = db.execute(stmt).scalar_one_or_none()
    if parcel is None:
        raise NotFoundError("Parcela no encontrada.")
    return parcel


def _next_version(db: DbSession, parcel_id: uuid.UUID) -> int:
    current = db.execute(
        select(func.max(PrescriptionMap.version)).where(PrescriptionMap.parcel_id == parcel_id)
    ).scalar_one()
    return int(current or 0) + 1


def _recompute(prescription: PrescriptionMap, parcel_area_ha: float) -> None:
    zones = list(prescription.zones)
    prescription.zone_count = len(zones)
    prescription.covered_area_ha = round(sum(z.area_ha for z in zones), 4)
    prescription.total_volume = round(sum(z.volume for z in zones), 2)
    prescription.min_rate = min((z.rate for z in zones), default=None)
    prescription.max_rate = max((z.rate for z in zones), default=None)
    prescription.avg_rate = (
        round(prescription.total_volume / prescription.covered_area_ha, 3)
        if prescription.covered_area_ha
        else None
    )
    prescription.coverage_pct = (
        round(prescription.covered_area_ha / parcel_area_ha * 100, 2) if parcel_area_ha else 0.0
    )


def _deactivate_siblings(db: DbSession, prescription: PrescriptionMap) -> None:
    db.query(PrescriptionMap).filter(
        PrescriptionMap.parcel_id == prescription.parcel_id,
        PrescriptionMap.id != prescription.id,
    ).update({"is_active": False}, synchronize_session=False)


# ------------------------------------------------------------------------ list
@router.get("/prescriptions", response_model=Page[PrescriptionSummary])
def list_prescriptions(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    parcel_id: uuid.UUID | None = Query(None),
    prescription_status: PrescriptionStatus | None = Query(None, alias="status"),
    is_active: bool | None = Query(None),
) -> Page[PrescriptionSummary]:
    principal.require(Permission.PRESCRIPTION_READ)

    stmt = select(PrescriptionMap)
    stmt = scope_to_tenant(stmt, PrescriptionMap, principal)
    stmt = active_only(stmt, PrescriptionMap)

    if principal.is_client:
        client_parcels = select(Parcel.id).where(Parcel.customer_id == principal.customer_id)
        stmt = stmt.where(PrescriptionMap.parcel_id.in_(client_parcels))
    if parcel_id:
        stmt = stmt.where(PrescriptionMap.parcel_id == parcel_id)
    if prescription_status:
        stmt = stmt.where(PrescriptionMap.status == prescription_status)
    if is_active is not None:
        stmt = stmt.where(PrescriptionMap.is_active.is_(is_active))
    if params.q:
        stmt = stmt.where(PrescriptionMap.name.ilike(f"%{params.q}%"))

    stmt = apply_sort(stmt, PrescriptionMap, params.sort, "-created_at")
    rows, total = paginate(db, stmt, params)
    return Page.build([_summary(db, p) for p in rows], total, params)


# --------------------------------------------------------------------- preview
@router.post(
    "/parcels/{parcel_id}/prescriptions/preview", response_model=PrescriptionPreviewResponse
)
def preview_prescription(
    parcel_id: uuid.UUID,
    payload: PrescriptionUploadRequest,
    principal: CurrentUser,
    db: DbSession,
) -> PrescriptionPreviewResponse:
    """Parse the uploaded file and report what would be created — nothing is
    persisted until the user approves the field mapping."""
    principal.require(Permission.PRESCRIPTION_WRITE)
    parcel = _get_parcel(db, principal, parcel_id)
    parcel_geom = geo.from_db(parcel.geometry)

    raw = get_storage().get_object(payload.file_key)
    result = prescription_parser.parse(
        raw,
        payload.filename,
        parcel_geometry=parcel_geom,
        rate_field=payload.rate_field,
        rate_unit=payload.rate_unit,
        clip_to_parcel=payload.clip_to_parcel,
    )

    available: list[str] = []
    try:
        features = geo.read_features(raw, payload.filename)
        available = sorted({str(k) for f in features[:5] for k in (f.get("properties") or {})})
    except Exception:
        available = []

    return PrescriptionPreviewResponse(
        detected_format=result.source_format,
        rate_field=result.rate_field,
        rate_unit=result.rate_unit,
        available_fields=available,
        zone_count=result.zone_count,
        covered_area_ha=result.covered_area_ha,
        coverage_pct=round(result.covered_area_ha / parcel.area_ha * 100, 2)
        if parcel.area_ha
        else 0,
        min_rate=result.min_rate,
        max_rate=result.max_rate,
        avg_rate=result.avg_rate,
        total_volume=result.total_volume,
        warnings=result.warnings,
        zones=[
            {
                "zone_index": z.zone_index,
                "rate": z.rate,
                "area_ha": z.area_ha,
                "volume": z.volume,
                "label": z.label,
                "geometry": geo.to_geojson(z.geometry),
            }
            for z in result.zones
        ],
    )


# ---------------------------------------------------------------------- create
@router.post("/parcels/{parcel_id}/prescriptions", response_model=PrescriptionOut, status_code=201)
def create_from_file(
    parcel_id: uuid.UUID,
    payload: PrescriptionUploadRequest,
    principal: CurrentUser,
    db: DbSession,
) -> PrescriptionOut:
    principal.require(Permission.PRESCRIPTION_WRITE)
    parcel = _get_parcel(db, principal, parcel_id)
    parcel_geom = geo.from_db(parcel.geometry)

    raw = get_storage().get_object(payload.file_key)
    prescription = PrescriptionMap(
        organization_id=parcel.organization_id,
        parcel_id=parcel.id,
        name=payload.name or payload.filename.rsplit(".", 1)[0][:200],
        version=_next_version(db, parcel.id),
        source_file_key=payload.file_key,
        source_filename=payload.filename,
        status=PrescriptionStatus.PARSING,
        created_by_id=principal.id,
        field_mapping={"rate_field": payload.rate_field} if payload.rate_field else {},
    )
    db.add(prescription)
    db.flush()

    try:
        result = prescription_parser.parse(
            raw,
            payload.filename,
            parcel_geometry=parcel_geom,
            rate_field=payload.rate_field,
            rate_unit=payload.rate_unit,
            clip_to_parcel=payload.clip_to_parcel,
        )
    except Exception as exc:
        prescription.status = PrescriptionStatus.FAILED
        prescription.parse_error = str(exc)
        db.flush()
        audit.record(
            db,
            action=AuditAction.CREATE,
            user=principal.user,
            organization_id=parcel.organization_id,
            entity_type="PrescriptionMap",
            entity_id=prescription.id,
            summary=f"Error al procesar la prescripción '{payload.filename}'",
            data={"error": str(exc)},
        )
        db.refresh(prescription)
        return _detail(db, prescription)

    prescription.source_format = result.source_format
    prescription.rate_unit = result.rate_unit
    prescription.field_mapping = {"rate_field": result.rate_field}
    prescription.status = PrescriptionStatus.READY

    for zone in result.zones:
        db.add(
            PrescriptionZone(
                prescription_map_id=prescription.id,
                zone_index=zone.zone_index,
                label=zone.label,
                geometry=geo.to_db(zone.geometry),
                rate=zone.rate,
                area_ha=zone.area_ha,
                volume=zone.volume,
            )
        )

    db.flush()
    db.refresh(prescription)
    _recompute(prescription, parcel.area_ha)
    _deactivate_siblings(db, prescription)

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="PrescriptionMap",
        entity_id=prescription.id,
        summary=(
            f"Prescripción v{prescription.version} para '{parcel.name}': "
            f"{prescription.zone_count} zonas, {prescription.total_volume} L"
        ),
    )

    out = _detail(db, prescription)
    out.warnings = result.warnings
    return out


@router.post(
    "/parcels/{parcel_id}/prescriptions/manual", response_model=PrescriptionOut, status_code=201
)
def create_manual(
    parcel_id: uuid.UUID,
    payload: PrescriptionManualCreate,
    principal: CurrentUser,
    db: DbSession,
) -> PrescriptionOut:
    """Author a prescription without a file: a uniform rate, or drawn zones."""
    principal.require(Permission.PRESCRIPTION_WRITE)
    parcel = _get_parcel(db, principal, parcel_id)
    parcel_geom = geo.from_db(parcel.geometry)
    if parcel_geom is None:
        raise ValidationError("La parcela no tiene geometría.")

    prescription = PrescriptionMap(
        organization_id=parcel.organization_id,
        parcel_id=parcel.id,
        name=payload.name,
        version=_next_version(db, parcel.id),
        source_format=PrescriptionSourceFormat.MANUAL,
        status=PrescriptionStatus.READY,
        rate_unit=payload.rate_unit,
        notes=payload.notes,
        created_by_id=principal.id,
    )
    db.add(prescription)
    db.flush()

    if payload.uniform_rate is not None:
        area = geo.area_hectares(parcel_geom)
        db.add(
            PrescriptionZone(
                prescription_map_id=prescription.id,
                zone_index=0,
                label="Dosis uniforme",
                geometry=geo.to_db(parcel_geom),
                rate=payload.uniform_rate,
                area_ha=area,
                volume=round(payload.uniform_rate * area, 3),
            )
        )
    else:
        for index, zone in enumerate(payload.zones):
            polygon = geo.validate_polygon(zone.geometry.to_dict())
            clipped = geo.clip_to(polygon, parcel_geom)
            if clipped is None:
                raise ValidationError(
                    f"La zona {index + 1} está completamente fuera de la parcela.",
                    code="zone_outside_parcel",
                )
            area = geo.area_hectares(clipped)
            db.add(
                PrescriptionZone(
                    prescription_map_id=prescription.id,
                    zone_index=index,
                    label=zone.label,
                    geometry=geo.to_db(clipped),
                    rate=zone.rate,
                    area_ha=area,
                    volume=round(zone.rate * area, 3),
                    product_id=zone.product_id,
                )
            )

    db.flush()
    db.refresh(prescription)
    _recompute(prescription, parcel.area_ha)
    _deactivate_siblings(db, prescription)

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=parcel.organization_id,
        entity_type="PrescriptionMap",
        entity_id=prescription.id,
        summary=f"Prescripción manual v{prescription.version} para '{parcel.name}'",
    )
    return _detail(db, prescription)


# --------------------------------------------------------------- read / update
@router.get("/prescriptions/{prescription_id}", response_model=PrescriptionOut)
def get_prescription(
    prescription_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> PrescriptionOut:
    principal.require(Permission.PRESCRIPTION_READ)
    return _detail(db, _get_scoped(db, principal, prescription_id))


@router.patch("/prescriptions/{prescription_id}", response_model=PrescriptionOut)
def update_prescription(
    prescription_id: uuid.UUID,
    payload: PrescriptionUpdate,
    principal: CurrentUser,
    db: DbSession,
) -> PrescriptionOut:
    principal.require(Permission.PRESCRIPTION_WRITE)
    prescription = _get_scoped(db, principal, prescription_id)

    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(prescription, key, value)
    if changes.get("is_active"):
        _deactivate_siblings(db, prescription)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=prescription.organization_id,
        entity_type="PrescriptionMap",
        entity_id=prescription.id,
        summary=f"Prescripción actualizada: {prescription.name}",
    )
    return _detail(db, prescription)


@router.patch("/prescriptions/{prescription_id}/zones", response_model=PrescriptionOut)
def override_zone_rates(
    prescription_id: uuid.UUID,
    payload: list[PrescriptionZoneRateUpdate],
    principal: CurrentUser,
    db: DbSession,
) -> PrescriptionOut:
    """Per-zone rate override, recomputing volumes and statistics."""
    principal.require(Permission.PRESCRIPTION_WRITE)
    prescription = _get_scoped(db, principal, prescription_id)

    in_use = db.execute(
        select(func.count(Job.id)).where(
            Job.prescription_map_id == prescription.id,
            Job.status.in_([JobStatus.IN_PROGRESS, JobStatus.COMPLETED, JobStatus.VERIFIED]),
            Job.deleted_at.is_(None),
        )
    ).scalar_one()
    if in_use:
        raise ConflictError(
            "No se puede modificar una prescripción ya utilizada en trabajos ejecutados. "
            "Cree una versión nueva.",
            code="prescription_in_use",
        )

    zones = {z.id: z for z in prescription.zones}
    for override in payload:
        zone = zones.get(override.zone_id)
        if zone is None:
            raise NotFoundError(f"Zona {override.zone_id} no encontrada.")
        zone.rate = override.rate
        zone.volume = round(override.rate * zone.area_ha, 3)

    parcel = db.get(Parcel, prescription.parcel_id)
    _recompute(prescription, parcel.area_ha if parcel else 0.0)
    db.flush()
    db.refresh(prescription)
    return _detail(db, prescription)


@router.post("/prescriptions/{prescription_id}/set-active", response_model=PrescriptionOut)
def set_active(
    prescription_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> PrescriptionOut:
    principal.require(Permission.PRESCRIPTION_WRITE)
    prescription = _get_scoped(db, principal, prescription_id)
    if prescription.status != PrescriptionStatus.READY:
        raise ConflictError("Solo se puede activar una prescripción procesada correctamente.")

    prescription.is_active = True
    _deactivate_siblings(db, prescription)
    return _detail(db, prescription)


@router.post(
    "/prescriptions/{prescription_id}/duplicate", response_model=PrescriptionOut, status_code=201
)
def duplicate_prescription(
    prescription_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> PrescriptionOut:
    principal.require(Permission.PRESCRIPTION_WRITE)
    source = _get_scoped(db, principal, prescription_id)

    clone = PrescriptionMap(
        organization_id=source.organization_id,
        parcel_id=source.parcel_id,
        name=f"{source.name} (copia)",
        version=_next_version(db, source.parcel_id),
        source_format=source.source_format,
        status=PrescriptionStatus.READY,
        rate_unit=source.rate_unit,
        notes=source.notes,
        created_by_id=principal.id,
        is_active=False,
    )
    db.add(clone)
    db.flush()

    for zone in source.zones:
        db.add(
            PrescriptionZone(
                prescription_map_id=clone.id,
                zone_index=zone.zone_index,
                label=zone.label,
                geometry=zone.geometry,
                rate=zone.rate,
                area_ha=zone.area_ha,
                volume=zone.volume,
                product_id=zone.product_id,
            )
        )

    db.flush()
    db.refresh(clone)
    parcel = db.get(Parcel, clone.parcel_id)
    _recompute(clone, parcel.area_ha if parcel else 0.0)
    return _detail(db, clone)


@router.delete("/prescriptions/{prescription_id}", response_model=MessageResponse)
def delete_prescription(
    prescription_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.PRESCRIPTION_DELETE)
    prescription = _get_scoped(db, principal, prescription_id)

    referenced = db.execute(
        select(func.count(Job.id)).where(
            Job.prescription_map_id == prescription.id,
            Job.status != JobStatus.CANCELLED,
            Job.deleted_at.is_(None),
        )
    ).scalar_one()
    if referenced:
        raise ConflictError(
            f"No se puede eliminar: {referenced} trabajo(s) usan esta prescripción.",
            code="prescription_referenced",
        )

    prescription.deleted_at = utcnow()
    prescription.is_active = False
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=prescription.organization_id,
        entity_type="PrescriptionMap",
        entity_id=prescription.id,
        summary=f"Prescripción eliminada: {prescription.name}",
    )
    return MessageResponse(message="Prescripción eliminada.")


# --------------------------------------------------------------------- compare
@router.get(
    "/prescriptions/{left_id}/compare/{right_id}", response_model=PrescriptionCompareResponse
)
def compare(
    left_id: uuid.UUID, right_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> PrescriptionCompareResponse:
    principal.require(Permission.PRESCRIPTION_READ)
    left = _get_scoped(db, principal, left_id)
    right = _get_scoped(db, principal, right_id)

    def _delta(a: float | None, b: float | None) -> float | None:
        return round(b - a, 3) if a is not None and b is not None else None

    return PrescriptionCompareResponse(
        left=_summary(db, left),
        right=_summary(db, right),
        delta_total_volume=_delta(left.total_volume, right.total_volume),
        delta_avg_rate=_delta(left.avg_rate, right.avg_rate),
        delta_covered_area_ha=_delta(left.covered_area_ha, right.covered_area_ha),
    )


# ---------------------------------------------------------------------- export
@router.get("/prescriptions/{prescription_id}/export")
def export_prescription(
    prescription_id: uuid.UUID,
    principal: CurrentUser,
    db: DbSession,
    export_format: str = Query("geojson", alias="format", pattern="^(geojson|isoxml|csv)$"),
) -> Response:
    """Export in the format the drone controller consumes."""
    principal.require(Permission.PRESCRIPTION_READ)
    prescription = _get_scoped(db, principal, prescription_id)

    zones: list[dict[str, Any]] = [
        {
            "zone_index": z.zone_index,
            "rate": z.rate,
            "area_ha": z.area_ha,
            "volume": z.volume,
            "geometry": geo.to_geojson(z.geometry),
        }
        for z in prescription.zones
    ]
    safe = (
        "".join(c for c in prescription.name if c.isalnum() or c in " -_").strip() or "prescripcion"
    )
    unit = str(prescription.rate_unit).replace("_", "/").lower()

    if export_format == "isoxml":
        body = prescription_parser.zones_to_isoxml(zones, prescription.name, unit)
        return Response(
            body,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{safe}-TASKDATA.xml"'},
        )

    if export_format == "csv":
        from app.services.exports import to_csv

        rows = [
            {
                "Zona": z["zone_index"] + 1,
                "Dosis": z["rate"],
                "Unidad": unit,
                "Superficie (ha)": z["area_ha"],
                "Volumen": z["volume"],
            }
            for z in zones
        ]
        body = to_csv(rows)
        return Response(
            body,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}.csv"'},
        )

    body = json.dumps(prescription_parser.zones_to_geojson(zones, unit), ensure_ascii=False)
    return Response(
        body,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="{safe}.geojson"'},
    )
