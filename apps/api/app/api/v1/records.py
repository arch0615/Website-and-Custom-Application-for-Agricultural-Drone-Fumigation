"""Treatment register.

Deliberately asymmetric CRUD: there is no create endpoint (records are built
automatically on job completion) and no delete endpoint at all. Corrections go
through /amend, which supersedes rather than overwrites.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import Select, select

from app.api.deps import CurrentUser, DbSession, scope_to_tenant
from app.core.errors import ComplianceError, NotFoundError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.compliance import TreatmentRecord
from app.models.enums import AuditAction
from app.models.identity import Organization
from app.models.parcel import Parcel
from app.schemas.compliance import (
    TreatmentRecordAmend,
    TreatmentRecordOut,
    TreatmentRecordSummary,
    TreatmentRecordUpdate,
)
from app.services import audit, compliance, exports, geo, weather

router = APIRouter(prefix="/treatment-records", tags=["treatment-register"])


def _summary(record: TreatmentRecord) -> TreatmentRecordSummary:
    out = TreatmentRecordSummary.model_validate(record)
    out.is_signed = record.is_signed
    out.is_current = record.is_current
    return out


def _detail(record: TreatmentRecord) -> TreatmentRecordOut:
    out = TreatmentRecordOut.model_validate(record)
    out.is_signed = record.is_signed
    out.is_current = record.is_current
    out.parcel_geometry = geo.to_geojson(record.parcel_geometry_snapshot)
    out.wind_direction_label = weather.wind_direction_label(record.wind_direction_deg)
    out.integrity_valid = compliance.verify_integrity(record)
    return out


def _get_scoped(db: DbSession, principal: CurrentUser, record_id: uuid.UUID) -> TreatmentRecord:
    stmt = select(TreatmentRecord).where(TreatmentRecord.id == record_id)
    stmt = scope_to_tenant(stmt, TreatmentRecord, principal)
    record = db.execute(stmt).scalar_one_or_none()
    if record is None:
        raise NotFoundError("Registro de tratamiento no encontrado.")
    return record


def _filtered(
    principal: CurrentUser,
    *,
    date_from: datetime | None,
    date_to: datetime | None,
    parcel_id: uuid.UUID | None,
    customer_id: uuid.UUID | None,
    product: str | None,
    crop: str | None,
    signed: bool | None,
    include_superseded: bool,
    q: str | None = None,
) -> Select[Any]:
    stmt = select(TreatmentRecord)
    stmt = scope_to_tenant(stmt, TreatmentRecord, principal)
    if not include_superseded:
        stmt = stmt.where(TreatmentRecord.superseded_at.is_(None))
    if date_from:
        stmt = stmt.where(TreatmentRecord.start_at >= date_from)
    if date_to:
        stmt = stmt.where(TreatmentRecord.start_at <= date_to)
    if parcel_id:
        stmt = stmt.where(TreatmentRecord.parcel_id == parcel_id)
    if customer_id:
        stmt = stmt.where(TreatmentRecord.customer_id == customer_id)
    if product:
        stmt = stmt.where(TreatmentRecord.product_name.ilike(f"%{product}%"))
    if crop:
        stmt = stmt.where(TreatmentRecord.crop.ilike(f"%{crop}%"))
    if signed is True:
        stmt = stmt.where(TreatmentRecord.signed_at.is_not(None))
    if signed is False:
        stmt = stmt.where(TreatmentRecord.signed_at.is_(None))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            TreatmentRecord.job_code.ilike(like)
            | TreatmentRecord.parcel_name.ilike(like)
            | TreatmentRecord.product_name.ilike(like)
            | TreatmentRecord.registration_number.ilike(like)
        )
    return stmt


@router.get("", response_model=Page[TreatmentRecordSummary])
def list_records(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    parcel_id: uuid.UUID | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
    product: str | None = Query(None),
    crop: str | None = Query(None),
    signed: bool | None = Query(None),
    include_superseded: bool = Query(False),
) -> Page[TreatmentRecordSummary]:
    principal.require(Permission.RECORD_READ)

    stmt = _filtered(
        principal,
        date_from=date_from,
        date_to=date_to,
        parcel_id=parcel_id,
        customer_id=customer_id,
        product=product,
        crop=crop,
        signed=signed,
        include_superseded=include_superseded,
        q=params.q,
    )
    stmt = apply_sort(stmt, TreatmentRecord, params.sort, "-start_at")
    rows, total = paginate(db, stmt, params)
    return Page.build([_summary(r) for r in rows], total, params)


@router.get("/{record_id}", response_model=TreatmentRecordOut)
def get_record(record_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> TreatmentRecordOut:
    principal.require(Permission.RECORD_READ)
    return _detail(_get_scoped(db, principal, record_id))


@router.patch("/{record_id}", response_model=TreatmentRecordOut)
def update_record(
    record_id: uuid.UUID,
    payload: TreatmentRecordUpdate,
    principal: CurrentUser,
    db: DbSession,
) -> TreatmentRecordOut:
    """Editable only before signing. Afterwards the record is immutable."""
    principal.require(Permission.RECORD_AMEND)
    record = _get_scoped(db, principal, record_id)

    if record.is_signed:
        raise ComplianceError(
            "El registro está firmado. Use una rectificación para corregirlo.",
            code="record_signed",
        )

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(record, k) for k in changes}
    for key, value in changes.items():
        setattr(record, key, value)
    record.record_hash = compliance.compute_hash(record)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=record.organization_id,
        entity_type="TreatmentRecord",
        entity_id=record.id,
        summary=f"Registro modificado antes de firma: {record.job_code}",
        data=audit.diff(before, changes),
    )
    return _detail(record)


@router.post("/{record_id}/sign", response_model=TreatmentRecordOut)
def sign_record(record_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> TreatmentRecordOut:
    principal.require(Permission.RECORD_SIGN)
    record = _get_scoped(db, principal, record_id)

    compliance.sign(record, principal.user)

    audit.record(
        db,
        action=AuditAction.SIGN,
        user=principal.user,
        organization_id=record.organization_id,
        entity_type="TreatmentRecord",
        entity_id=record.id,
        summary=f"Registro firmado: {record.job_code}",
        data={"hash": record.record_hash},
    )
    return _detail(record)


@router.post("/{record_id}/amend", response_model=TreatmentRecordOut)
def amend_record(
    record_id: uuid.UUID,
    payload: TreatmentRecordAmend,
    principal: CurrentUser,
    db: DbSession,
) -> TreatmentRecordOut:
    """Create a superseding record. The original stays queryable forever."""
    principal.require(Permission.RECORD_AMEND)
    original = _get_scoped(db, principal, record_id)

    if not original.is_current:
        raise ComplianceError(
            "Este registro ya ha sido rectificado por otro posterior.",
            code="already_superseded",
        )

    amended = compliance.amend(db, original, payload.changes, payload.reason, principal.user)
    db.flush()

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=original.organization_id,
        entity_type="TreatmentRecord",
        entity_id=amended.id,
        summary=f"Rectificación del registro {original.job_code}",
        data={"reason": payload.reason, "supersedes": str(original.id)},
    )
    return _detail(amended)


@router.get("/{record_id}/certificate")
def certificate(record_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> Response:
    """Print-ready certificate. The browser's Save-as-PDF produces the document."""
    principal.require(Permission.RECORD_EXPORT)
    record = _get_scoped(db, principal, record_id)
    organization = db.get(Organization, record.organization_id)

    html = exports.render_certificate(record, organization)
    audit.record(
        db,
        action=AuditAction.EXPORT,
        user=principal.user,
        organization_id=record.organization_id,
        entity_type="TreatmentRecord",
        entity_id=record.id,
        summary=f"Certificado emitido: {record.job_code}",
    )
    return Response(html, media_type="text/html; charset=utf-8")


@router.get("/export/csv")
def export_csv(
    principal: CurrentUser,
    db: DbSession,
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    parcel_id: uuid.UUID | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
    product: str | None = Query(None),
    crop: str | None = Query(None),
) -> Response:
    principal.require(Permission.RECORD_EXPORT)

    stmt = _filtered(
        principal,
        date_from=date_from,
        date_to=date_to,
        parcel_id=parcel_id,
        customer_id=customer_id,
        product=product,
        crop=crop,
        signed=None,
        include_superseded=False,
    ).order_by(TreatmentRecord.start_at)

    records = list(db.execute(stmt).scalars().all())
    body = exports.to_csv(
        [exports.treatment_record_row(r) for r in records], exports.TREATMENT_COLUMNS
    )

    audit.record(
        db,
        action=AuditAction.EXPORT,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="TreatmentRecord",
        summary=f"Exportación del registro: {len(records)} tratamientos",
    )
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="registro-tratamientos-{stamp}.csv"'
        },
    )


@router.get("/export/field-notebook")
def field_notebook(
    principal: CurrentUser,
    db: DbSession,
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    parcel_id: uuid.UUID | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
) -> Response:
    """Cuaderno de campo: the compilation an inspection asks for."""
    principal.require(Permission.RECORD_EXPORT)

    stmt = _filtered(
        principal,
        date_from=date_from,
        date_to=date_to,
        parcel_id=parcel_id,
        customer_id=customer_id,
        product=None,
        crop=None,
        signed=None,
        include_superseded=False,
    ).order_by(TreatmentRecord.start_at)

    records = list(db.execute(stmt).scalars().all())
    organization = db.get(Organization, principal.organization_id)

    title = organization.name if organization else "Explotación"
    if parcel_id:
        parcel = db.get(Parcel, parcel_id)
        if parcel:
            title = f"Parcela {parcel.name}"
    period = " — ".join(
        filter(
            None,
            [
                date_from.strftime("%d/%m/%Y") if date_from else "Inicio",
                date_to.strftime("%d/%m/%Y") if date_to else "Actualidad",
            ],
        )
    )

    html = exports.render_field_notebook(records, organization, title, period)
    audit.record(
        db,
        action=AuditAction.EXPORT,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="TreatmentRecord",
        summary=f"Cuaderno de campo generado ({len(records)} tratamientos)",
    )
    return Response(html, media_type="text/html; charset=utf-8")


@router.get("/export/geojson")
def export_geojson(
    principal: CurrentUser,
    db: DbSession,
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
) -> Response:
    """Spatial export for GIS: treated areas with their application attributes."""
    principal.require(Permission.RECORD_EXPORT)

    stmt = _filtered(
        principal,
        date_from=date_from,
        date_to=date_to,
        parcel_id=None,
        customer_id=None,
        product=None,
        crop=None,
        signed=None,
        include_superseded=False,
    )
    features = []
    for record in db.execute(stmt).scalars().all():
        geometry = geo.to_geojson(record.parcel_geometry_snapshot)
        if geometry is None:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "job_code": record.job_code,
                    "parcel": record.parcel_name,
                    "crop": record.crop,
                    "treated_area_ha": record.treated_area_ha,
                    "product": record.product_name,
                    "registration_number": record.registration_number,
                    "dose": record.dose,
                    "start_at": record.start_at.isoformat() if record.start_at else None,
                    "operator": record.operator_name,
                    "signed": record.is_signed,
                },
            }
        )

    body = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False)
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(
        body,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="tratamientos-{stamp}.geojson"'},
    )
