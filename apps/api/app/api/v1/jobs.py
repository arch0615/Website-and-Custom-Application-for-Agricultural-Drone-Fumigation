"""Spray jobs: planning, scheduling, field execution and verification."""

from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, active_only, scope_to_tenant
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.catalog import Drone, MaintenanceWindow, Product
from app.models.compliance import TreatmentRecord
from app.models.crm import Customer
from app.models.enums import (
    AuditAction,
    DroneStatus,
    JobPriority,
    JobStatus,
    NotificationKind,
    ServiceType,
)
from app.models.identity import Organization, User
from app.models.job import Job, JobAttachment, JobEvent
from app.models.parcel import Parcel
from app.models.prescription import PrescriptionMap
from app.schemas.common import MessageResponse
from app.schemas.job import (
    JobAttachmentIn,
    JobAttachmentOut,
    JobBulkCreate,
    JobCancelRequest,
    JobClientRequest,
    JobCompleteRequest,
    JobCreate,
    JobEventOut,
    JobHoldRequest,
    JobOut,
    JobRecurringCreate,
    JobScheduleRequest,
    JobStartRequest,
    JobStatusChange,
    JobSummary,
    JobUpdate,
    PreflightResponse,
    ScheduleConflict,
)
from app.services import audit, compliance, email, exports, geo, jobstate, weather
from app.services.storage import get_storage

router = APIRouter(prefix="/jobs", tags=["jobs"])

OPEN_STATUSES = [JobStatus.DRAFT, JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.ON_HOLD]


# ---------------------------------------------------------------------- helpers
def _next_code(db: DbSession, organization: Organization) -> str:
    """Sequential, human-readable and gap-free: JOB-2026-0142."""
    organization.job_code_sequence += 1
    db.flush()
    return compliance.next_reference(organization.job_code_prefix, organization.job_code_sequence)


def _log_event(
    db: DbSession,
    job: Job,
    action: str,
    principal: CurrentUser,
    *,
    from_status: JobStatus | None = None,
    to_status: JobStatus | None = None,
    reason: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    db.add(
        JobEvent(
            job_id=job.id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
            actor_id=principal.id,
            actor_name=principal.user.full_name,
            data=data or {},
            created_at=utcnow(),
        )
    )


def _names(db: DbSession, jobs: list[Job]) -> dict[str, dict[uuid.UUID, str]]:
    """One batched lookup per related table, rather than N+1 per row."""

    def _map(model: Any, ids: set[uuid.UUID], attr: str) -> dict[uuid.UUID, str]:
        if not ids:
            return {}
        rows = db.execute(select(model).where(model.id.in_(ids))).scalars().all()
        return {r.id: getattr(r, attr) for r in rows}

    return {
        "parcels": _map(Parcel, {j.parcel_id for j in jobs if j.parcel_id}, "name"),
        "customers": _map(Customer, {j.customer_id for j in jobs if j.customer_id}, "name"),
        "products": _map(Product, {j.product_id for j in jobs if j.product_id}, "commercial_name"),
        "operators": _map(
            User, {j.assigned_operator_id for j in jobs if j.assigned_operator_id}, "full_name"
        ),
        "drones": _map(Drone, {j.drone_id for j in jobs if j.drone_id}, "name"),
    }


def _summary(job: Job, names: dict[str, dict[uuid.UUID, str]]) -> JobSummary:
    out = JobSummary.model_validate(job)
    out.parcel_name = names["parcels"].get(job.parcel_id) or job.parcel_name_snapshot
    out.customer_name = names["customers"].get(job.customer_id) if job.customer_id else None
    out.product_name = names["products"].get(job.product_id) if job.product_id else None
    out.operator_name = (
        names["operators"].get(job.assigned_operator_id) if job.assigned_operator_id else None
    )
    out.drone_name = names["drones"].get(job.drone_id) if job.drone_id else None
    out.progress_pct = job.progress_pct
    out.is_overdue = bool(
        job.scheduled_start
        and job.status in (JobStatus.SCHEDULED, JobStatus.DRAFT)
        and job.scheduled_start < utcnow()
    )
    return out


def _detail(db: DbSession, job: Job) -> JobOut:
    names = _names(db, [job])
    out = JobOut.model_validate(job)
    out.parcel_name = names["parcels"].get(job.parcel_id) or job.parcel_name_snapshot
    out.customer_name = names["customers"].get(job.customer_id) if job.customer_id else None
    out.product_name = names["products"].get(job.product_id) if job.product_id else None
    out.operator_name = (
        names["operators"].get(job.assigned_operator_id) if job.assigned_operator_id else None
    )
    out.drone_name = names["drones"].get(job.drone_id) if job.drone_id else None
    out.progress_pct = job.progress_pct
    out.is_overdue = bool(
        job.scheduled_start
        and job.status in (JobStatus.SCHEDULED, JobStatus.DRAFT)
        and job.scheduled_start < utcnow()
    )
    out.wind_direction_label = weather.wind_direction_label(job.wind_direction_deg)
    out.allowed_transitions = jobstate.allowed_transitions(JobStatus(job.status))
    out.locked_fields = jobstate.locked_fields_for(JobStatus(job.status))

    if job.prescription_map_id:
        prescription = db.get(PrescriptionMap, job.prescription_map_id)
        out.prescription_name = (
            f"{prescription.name} (v{prescription.version})" if prescription else None
        )

    parcel = db.get(Parcel, job.parcel_id)
    out.parcel_geometry = geo.to_geojson(job.parcel_geometry_snapshot) or (
        geo.to_geojson(parcel.geometry) if parcel else None
    )

    out.events = [JobEventOut.model_validate(e) for e in job.events]
    storage = get_storage()
    attachments = []
    for attachment in job.attachments:
        item = JobAttachmentOut.model_validate(attachment)
        item.download_url = storage.presign_download(attachment.file_key, attachment.filename)
        attachments.append(item)
    out.attachments = attachments

    record = db.execute(
        select(TreatmentRecord).where(
            TreatmentRecord.job_id == job.id, TreatmentRecord.superseded_at.is_(None)
        )
    ).scalar_one_or_none()
    out.has_treatment_record = record is not None
    out.treatment_record_id = record.id if record else None
    return out


def _get_scoped(db: DbSession, principal: CurrentUser, job_id: uuid.UUID) -> Job:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(selectinload(Job.events), selectinload(Job.attachments))
    )
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = active_only(stmt, Job)
    job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Trabajo no encontrado.")
    return job


def _get_parcel(db: DbSession, principal: CurrentUser, parcel_id: uuid.UUID) -> Parcel:
    stmt = select(Parcel).where(Parcel.id == parcel_id)
    stmt = scope_to_tenant(stmt, Parcel, principal)
    stmt = active_only(stmt, Parcel)
    parcel = db.execute(stmt).scalar_one_or_none()
    if parcel is None:
        raise NotFoundError("Parcela no encontrada.")
    return parcel


def _find_conflicts(
    db: DbSession,
    organization_id: uuid.UUID,
    start: datetime,
    end: datetime | None,
    operator_id: uuid.UUID | None,
    drone_id: uuid.UUID | None,
    exclude_job_id: uuid.UUID | None = None,
) -> list[ScheduleConflict]:
    """Double-booking checks for the operator, the drone and maintenance."""
    conflicts: list[ScheduleConflict] = []
    window_end = end or start + timedelta(hours=2)

    if operator_id or drone_id:
        stmt = select(Job).where(
            Job.organization_id == organization_id,
            Job.deleted_at.is_(None),
            Job.status.in_([JobStatus.SCHEDULED, JobStatus.IN_PROGRESS]),
            Job.scheduled_start.is_not(None),
            Job.scheduled_start < window_end,
            func.coalesce(Job.scheduled_end, Job.scheduled_start + timedelta(hours=2)) > start,
        )
        if exclude_job_id:
            stmt = stmt.where(Job.id != exclude_job_id)
        criteria = []
        if operator_id:
            criteria.append(Job.assigned_operator_id == operator_id)
        if drone_id:
            criteria.append(Job.drone_id == drone_id)
        stmt = stmt.where(or_(*criteria))

        for other in db.execute(stmt).scalars().all():
            if operator_id and other.assigned_operator_id == operator_id:
                conflicts.append(
                    ScheduleConflict(
                        kind="operator",
                        job_id=other.id,
                        job_code=other.code,
                        message=f"El operador ya tiene el trabajo {other.code} en esa franja.",
                    )
                )
            if drone_id and other.drone_id == drone_id:
                conflicts.append(
                    ScheduleConflict(
                        kind="drone",
                        job_id=other.id,
                        job_code=other.code,
                        message=f"El dron ya está asignado al trabajo {other.code} en esa franja.",
                    )
                )

    if drone_id:
        window = db.execute(
            select(MaintenanceWindow).where(
                MaintenanceWindow.drone_id == drone_id,
                MaintenanceWindow.starts_at < window_end,
                MaintenanceWindow.ends_at > start,
            )
        ).scalar_one_or_none()
        if window:
            conflicts.append(
                ScheduleConflict(
                    kind="maintenance",
                    message=(
                        f"El dron está en mantenimiento del {window.starts_at:%d/%m %H:%M} "
                        f"al {window.ends_at:%d/%m %H:%M}."
                    ),
                )
            )

    return conflicts


def _plan_volume(job: Job, prescription: PrescriptionMap | None) -> float | None:
    if prescription and prescription.total_volume:
        return prescription.total_volume
    if job.dose and job.target_area_ha:
        return round(job.dose * job.target_area_ha, 2)
    return None


# ------------------------------------------------------------------------- list
@router.get("", response_model=Page[JobSummary])
def list_jobs(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    job_status: list[JobStatus] | None = Query(None, alias="status"),
    parcel_id: uuid.UUID | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
    operator_id: uuid.UUID | None = Query(None),
    drone_id: uuid.UUID | None = Query(None),
    product_id: uuid.UUID | None = Query(None),
    service_type: ServiceType | None = Query(None),
    priority: JobPriority | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    overdue: bool | None = Query(None),
    mine: bool = Query(False, description="Only jobs assigned to the caller"),
) -> Page[JobSummary]:
    principal.require(Permission.JOB_READ)

    stmt = select(Job)
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = active_only(stmt, Job)

    if job_status:
        stmt = stmt.where(Job.status.in_(job_status))
    if parcel_id:
        stmt = stmt.where(Job.parcel_id == parcel_id)
    if customer_id:
        stmt = stmt.where(Job.customer_id == customer_id)
    if operator_id:
        stmt = stmt.where(Job.assigned_operator_id == operator_id)
    if drone_id:
        stmt = stmt.where(Job.drone_id == drone_id)
    if product_id:
        stmt = stmt.where(Job.product_id == product_id)
    if service_type:
        stmt = stmt.where(Job.service_type == service_type)
    if priority:
        stmt = stmt.where(Job.priority == priority)
    if date_from:
        stmt = stmt.where(Job.scheduled_start >= date_from)
    if date_to:
        stmt = stmt.where(Job.scheduled_start <= date_to)
    if mine:
        stmt = stmt.where(Job.assigned_operator_id == principal.id)
    if overdue:
        stmt = stmt.where(
            Job.scheduled_start < utcnow(),
            Job.status.in_([JobStatus.SCHEDULED, JobStatus.DRAFT]),
        )
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(Job.code.ilike(like) | Job.parcel_name_snapshot.ilike(like))

    stmt = apply_sort(stmt, Job, params.sort, "-created_at")
    rows, total = paginate(db, stmt, params)
    names = _names(db, list(rows))
    return Page.build([_summary(j, names) for j in rows], total, params)


@router.get("/today", response_model=list[JobSummary])
def my_today(principal: CurrentUser, db: DbSession) -> list[JobSummary]:
    """The operator's field screen: what to do now, in order."""
    principal.require(Permission.JOB_READ)
    now = utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    stmt = select(Job)
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = active_only(stmt, Job)
    stmt = stmt.where(
        Job.assigned_operator_id == principal.id,
        Job.status.in_([JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.ON_HOLD]),
        or_(
            Job.scheduled_start.between(start, end),
            Job.status == JobStatus.IN_PROGRESS,
            Job.scheduled_start < start,  # carried over from a previous day
        ),
    ).order_by(Job.sequence_order.nulls_last(), Job.scheduled_start)

    rows = list(db.execute(stmt).scalars().all())
    names = _names(db, rows)
    return [_summary(j, names) for j in rows]


@router.get("/calendar", response_model=list[JobSummary])
def calendar(
    principal: CurrentUser,
    db: DbSession,
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    operator_id: uuid.UUID | None = Query(None),
) -> list[JobSummary]:
    principal.require(Permission.JOB_READ)

    stmt = select(Job)
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = active_only(stmt, Job)
    stmt = stmt.where(
        Job.scheduled_start.is_not(None),
        Job.scheduled_start >= date_from,
        Job.scheduled_start <= date_to,
        Job.status != JobStatus.CANCELLED,
    )
    if operator_id:
        stmt = stmt.where(Job.assigned_operator_id == operator_id)

    rows = list(db.execute(stmt.order_by(Job.scheduled_start)).scalars().all())
    names = _names(db, rows)
    return [_summary(j, names) for j in rows]


# ----------------------------------------------------------------------- create
@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, principal: CurrentUser, db: DbSession) -> JobOut:
    principal.require(Permission.JOB_WRITE)
    parcel = _get_parcel(db, principal, payload.parcel_id)
    organization = db.get(Organization, principal.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    prescription: PrescriptionMap | None = None
    if payload.prescription_map_id:
        prescription = db.get(PrescriptionMap, payload.prescription_map_id)
        if prescription is None or prescription.parcel_id != parcel.id:
            raise ValidationError(
                "La prescripción seleccionada no pertenece a esta parcela.",
                code="prescription_parcel_mismatch",
            )

    # Treated hectares exclude buffers and exclusion zones by construction.
    sprayable, _ = compliance.sprayable_area_ha(db, parcel)

    job = Job(
        **payload.model_dump(exclude={"status", "customer_id"}),
        organization_id=principal.organization_id,
        code=_next_code(db, organization),
        customer_id=payload.customer_id or parcel.customer_id,
        status=payload.status,
        target_area_ha=sprayable or parcel.area_ha,
        parcel_geometry_snapshot=parcel.geometry,
        parcel_name_snapshot=parcel.name,
        created_by_id=principal.id,
        updated_by_id=principal.id,
    )
    job.total_volume_planned_l = _plan_volume(job, prescription)
    db.add(job)
    db.flush()

    _log_event(db, job, "created", principal, to_status=JobStatus(job.status))

    if job.assigned_operator_id:
        _notify_assignment(db, job)

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo creado: {job.code} en '{parcel.name}'",
    )

    db.flush()
    db.refresh(job)
    return _detail(db, job)


def _notify_assignment(db: DbSession, job: Job) -> None:
    if not job.assigned_operator_id:
        return
    operator = db.get(User, job.assigned_operator_id)
    if operator is None:
        return
    audit.notify(
        db,
        organization_id=job.organization_id,
        user_id=operator.id,
        kind=NotificationKind.JOB_ASSIGNED,
        title=f"Trabajo asignado: {job.code}",
        body=f"Parcela {job.parcel_name_snapshot or ''}",
        link=f"/app/trabajos/{job.id}",
    )
    if operator.notify_email:
        product = db.get(Product, job.product_id) if job.product_id else None
        email.send(
            operator.email,
            "job_assigned",
            {
                "name": operator.full_name,
                "code": job.code,
                "parcel": job.parcel_name_snapshot or "",
                "scheduled": job.scheduled_start.strftime("%d/%m/%Y %H:%M")
                if job.scheduled_start
                else "Sin programar",
                "product": product.commercial_name if product else "—",
                "area": job.target_area_ha,
                "link": f"{settings.FRONTEND_URL}/app/trabajos/{job.id}",
            },
        )


@router.post("/bulk", response_model=list[JobSummary], status_code=status.HTTP_201_CREATED)
def bulk_create(payload: JobBulkCreate, principal: CurrentUser, db: DbSession) -> list[JobSummary]:
    """One job per selected parcel — the common "treat these ten plots" case."""
    principal.require(Permission.JOB_WRITE)
    organization = db.get(Organization, principal.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    created: list[Job] = []
    for parcel_id in payload.parcel_ids:
        parcel = _get_parcel(db, principal, parcel_id)
        sprayable, _ = compliance.sprayable_area_ha(db, parcel)

        prescription = None
        if payload.use_active_prescription:
            prescription = db.execute(
                select(PrescriptionMap).where(
                    PrescriptionMap.parcel_id == parcel.id,
                    PrescriptionMap.is_active.is_(True),
                    PrescriptionMap.deleted_at.is_(None),
                )
            ).scalar_one_or_none()

        job = Job(
            organization_id=principal.organization_id,
            code=_next_code(db, organization),
            parcel_id=parcel.id,
            customer_id=parcel.customer_id,
            prescription_map_id=prescription.id if prescription else None,
            product_id=payload.product_id,
            service_type=payload.service_type,
            priority=payload.priority,
            dose=payload.dose,
            dose_unit=payload.dose_unit,
            target_area_ha=sprayable or parcel.area_ha,
            scheduled_start=payload.scheduled_start,
            assigned_operator_id=payload.assigned_operator_id,
            drone_id=payload.drone_id,
            status=JobStatus.SCHEDULED if payload.scheduled_start else JobStatus.DRAFT,
            parcel_geometry_snapshot=parcel.geometry,
            parcel_name_snapshot=parcel.name,
            created_by_id=principal.id,
        )
        job.total_volume_planned_l = _plan_volume(job, prescription)
        db.add(job)
        db.flush()
        _log_event(db, job, "created", principal, to_status=JobStatus(job.status))
        created.append(job)

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Job",
        summary=f"{len(created)} trabajos creados en lote",
    )

    names = _names(db, created)
    return [_summary(j, names) for j in created]


@router.post("/recurring", response_model=list[JobSummary], status_code=status.HTTP_201_CREATED)
def create_recurring(
    payload: JobRecurringCreate, principal: CurrentUser, db: DbSession
) -> list[JobSummary]:
    principal.require(Permission.JOB_WRITE)
    parcel = _get_parcel(db, principal, payload.parcel_id)
    organization = db.get(Organization, principal.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    sprayable, _ = compliance.sprayable_area_ha(db, parcel)
    created: list[Job] = []
    current = payload.first_start
    until = datetime.combine(payload.until, datetime.max.time(), tzinfo=UTC)

    while current <= until and len(created) < 100:
        job = Job(
            organization_id=principal.organization_id,
            code=_next_code(db, organization),
            parcel_id=parcel.id,
            customer_id=parcel.customer_id,
            product_id=payload.product_id,
            service_type=payload.service_type,
            dose=payload.dose,
            target_area_ha=sprayable or parcel.area_ha,
            scheduled_start=current,
            assigned_operator_id=payload.assigned_operator_id,
            drone_id=payload.drone_id,
            status=JobStatus.SCHEDULED,
            parcel_geometry_snapshot=parcel.geometry,
            parcel_name_snapshot=parcel.name,
            created_by_id=principal.id,
        )
        job.total_volume_planned_l = _plan_volume(job, None)
        db.add(job)
        db.flush()
        _log_event(db, job, "created", principal, to_status=JobStatus.SCHEDULED)
        created.append(job)
        current = current + timedelta(days=payload.repeat_every_days)

    names = _names(db, created)
    return [_summary(j, names) for j in created]


@router.post("/request", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def client_request(payload: JobClientRequest, principal: CurrentUser, db: DbSession) -> JobOut:
    """A farmer asking for work. Always lands as DRAFT for the team to review."""
    principal.require(Permission.JOB_REQUEST)
    parcel = _get_parcel(db, principal, payload.parcel_id)
    organization = db.get(Organization, principal.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    sprayable, _ = compliance.sprayable_area_ha(db, parcel)
    job = Job(
        organization_id=principal.organization_id,
        code=_next_code(db, organization),
        parcel_id=parcel.id,
        customer_id=parcel.customer_id or principal.customer_id,
        service_type=payload.service_type,
        status=JobStatus.DRAFT,
        target_area_ha=sprayable or parcel.area_ha,
        scheduled_start=(
            datetime.combine(payload.preferred_start, datetime.min.time(), tzinfo=UTC)
            if payload.preferred_start
            else None
        ),
        notes=payload.notes,
        is_client_request=True,
        parcel_geometry_snapshot=parcel.geometry,
        parcel_name_snapshot=parcel.name,
        created_by_id=principal.id,
    )
    db.add(job)
    db.flush()
    _log_event(db, job, "client_requested", principal, to_status=JobStatus.DRAFT)

    admins = (
        db.execute(
            select(User).where(
                User.organization_id == principal.organization_id,
                User.role.in_(["ORG_ADMIN", "OPERATOR"]),
                User.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    audit.notify_many(
        db,
        organization_id=job.organization_id,
        user_ids=[a.id for a in admins],
        kind=NotificationKind.JOB_ASSIGNED,
        title=f"Nueva solicitud de cliente: {job.code}",
        body=f"Parcela {parcel.name}",
        link=f"/app/trabajos/{job.id}",
    )

    db.flush()
    db.refresh(job)
    return _detail(db, job)


# ------------------------------------------------------------------------- read
@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> JobOut:
    principal.require(Permission.JOB_READ)
    return _detail(db, _get_scoped(db, principal, job_id))


@router.get("/{job_id}/preflight", response_model=PreflightResponse)
def preflight(job_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> PreflightResponse:
    """Run the regulatory and safety checks without changing anything."""
    principal.require(Permission.JOB_READ)
    job = _get_scoped(db, principal, job_id)
    organization = db.get(Organization, job.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    observation = weather.WeatherObservation()
    parcel = db.get(Parcel, job.parcel_id)
    if parcel is not None and parcel.centroid is not None:
        point = geo.from_db(parcel.centroid)
        if point is not None:
            observation = weather.fetch(point.y, point.x)

    check = compliance.preflight(
        db,
        job,
        organization=organization,
        wind_speed_ms=observation.wind_speed_ms,
    )
    return PreflightResponse(
        passed=check.passed,
        blockers=check.blockers,
        warnings=check.warnings,
        weather=observation.to_dict(),
        wind_limit_ms=organization.wind_speed_limit_ms,
    )


# ----------------------------------------------------------------------- update
@router.patch("/{job_id}", response_model=JobOut)
def update_job(
    job_id: uuid.UUID, payload: JobUpdate, principal: CurrentUser, db: DbSession
) -> JobOut:
    principal.require(Permission.JOB_WRITE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)

    changes = payload.model_dump(exclude_unset=True)
    for field in changes:
        jobstate.assert_field_editable(current, field)

    before = {k: getattr(job, k) for k in changes}
    operator_changed = (
        "assigned_operator_id" in changes
        and changes["assigned_operator_id"] != job.assigned_operator_id
    )

    for key, value in changes.items():
        setattr(job, key, value)
    job.updated_by_id = principal.id

    if {"dose", "prescription_map_id"} & changes.keys():
        prescription = (
            db.get(PrescriptionMap, job.prescription_map_id) if job.prescription_map_id else None
        )
        job.total_volume_planned_l = _plan_volume(job, prescription)

    _log_event(db, job, "updated", principal, data=audit.diff(before, changes))
    if operator_changed and job.assigned_operator_id:
        _notify_assignment(db, job)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo actualizado: {job.code}",
        data=audit.diff(before, changes),
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/schedule", response_model=JobOut)
def schedule_job(
    job_id: uuid.UUID, payload: JobScheduleRequest, principal: CurrentUser, db: DbSession
) -> JobOut:
    principal.require(Permission.JOB_WRITE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)

    if current not in (JobStatus.DRAFT, JobStatus.SCHEDULED, JobStatus.ON_HOLD):
        raise ConflictError(
            f"No se puede programar un trabajo en estado '{jobstate.SPANISH_LABELS[current]}'.",
            code="not_schedulable",
        )

    operator_id = payload.assigned_operator_id or job.assigned_operator_id
    drone_id = payload.drone_id or job.drone_id

    conflicts = _find_conflicts(
        db,
        job.organization_id,
        payload.scheduled_start,
        payload.scheduled_end,
        operator_id,
        drone_id,
        exclude_job_id=job.id,
    )
    if conflicts and not payload.force:
        raise ConflictError(
            conflicts[0].message,
            code="schedule_conflict",
            details={"conflicts": [c.model_dump(mode="json") for c in conflicts]},
        )

    job.scheduled_start = payload.scheduled_start
    job.scheduled_end = payload.scheduled_end
    job.assigned_operator_id = operator_id
    job.drone_id = drone_id
    job.updated_by_id = principal.id

    if current in (JobStatus.DRAFT, JobStatus.ON_HOLD):
        jobstate.assert_transition(current, JobStatus.SCHEDULED)
        job.status = JobStatus.SCHEDULED
        job.hold_reason = None

    _log_event(
        db,
        job,
        "scheduled",
        principal,
        from_status=current,
        to_status=JobStatus(job.status),
        data={
            "scheduled_start": payload.scheduled_start.isoformat(),
            "forced": payload.force,
            "conflicts": [c.message for c in conflicts],
        },
    )
    if operator_id:
        _notify_assignment(db, job)

    db.flush()
    db.refresh(job)
    return _detail(db, job)


# -------------------------------------------------------------------- execution
@router.post("/{job_id}/start", response_model=JobOut)
def start_job(
    job_id: uuid.UUID, payload: JobStartRequest, principal: CurrentUser, db: DbSession
) -> JobOut:
    """Begin spraying. This is where the compliance guardrails actually bite."""
    principal.require(Permission.JOB_EXECUTE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    jobstate.assert_transition(current, JobStatus.IN_PROGRESS)

    if (
        job.assigned_operator_id
        and job.assigned_operator_id != principal.id
        and not principal.can(Permission.JOB_VERIFY)
    ):
        raise PermissionDeniedError("Este trabajo está asignado a otro operador.")

    organization = db.get(Organization, job.organization_id)
    if organization is None:
        raise NotFoundError("Organización no encontrada.")

    # Prefer the operator's confirmed reading; fall back to the provider.
    observation = weather.WeatherObservation()
    if payload.weather:
        observation = weather.WeatherObservation(
            wind_speed_ms=payload.weather.wind_speed_ms,
            wind_direction_deg=payload.weather.wind_direction_deg,
            temperature_c=payload.weather.temperature_c,
            humidity_pct=payload.weather.humidity_pct,
            source=payload.weather.source or "operator",
        )
    elif payload.latitude is not None and payload.longitude is not None:
        observation = weather.fetch(payload.latitude, payload.longitude)

    check = compliance.preflight(
        db,
        job,
        organization=organization,
        wind_speed_ms=observation.wind_speed_ms,
        wind_override_reason=payload.wind_override_reason,
    )
    check.raise_if_blocked()

    job.status = JobStatus.IN_PROGRESS
    job.started_at = utcnow()
    job.start_latitude = payload.latitude
    job.start_longitude = payload.longitude
    job.wind_speed_ms = observation.wind_speed_ms
    job.wind_direction_deg = observation.wind_direction_deg
    job.temperature_c = observation.temperature_c
    job.humidity_pct = observation.humidity_pct
    job.weather_source = observation.source
    job.wind_override_reason = payload.wind_override_reason
    job.updated_by_id = principal.id

    if job.drone_id:
        drone = db.get(Drone, job.drone_id)
        if drone:
            drone.status = DroneStatus.IN_USE

    _log_event(
        db,
        job,
        "started",
        principal,
        from_status=current,
        to_status=JobStatus.IN_PROGRESS,
        data={
            "weather": observation.to_dict(),
            "warnings": check.warnings,
            "position": [payload.latitude, payload.longitude],
            "checklist": {
                "licence_valid": payload.checklist_licence_valid,
                "product_correct": payload.checklist_product_correct,
                "tank_loaded": payload.checklist_tank_loaded,
                "weather_acceptable": payload.checklist_weather_acceptable,
            },
        },
    )
    audit.record(
        db,
        action=AuditAction.STATUS_CHANGE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo iniciado: {job.code}",
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/complete", response_model=JobOut)
def complete_job(
    job_id: uuid.UUID, payload: JobCompleteRequest, principal: CurrentUser, db: DbSession
) -> JobOut:
    """Finish spraying. Automatically builds the treatment register entry."""
    principal.require(Permission.JOB_EXECUTE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    jobstate.assert_transition(current, JobStatus.COMPLETED)

    # A large gap between plan and reality must be explained, not silently stored.
    if job.target_area_ha:
        deviation = abs(payload.actual_area_ha - job.target_area_ha) / job.target_area_ha
        if deviation > 0.10 and not payload.deviation_reason:
            raise ValidationError(
                f"La superficie real difiere un {deviation * 100:.0f}% de la prevista. "
                "Indique el motivo de la desviación.",
                code="deviation_reason_required",
                details={"planned_ha": job.target_area_ha, "actual_ha": payload.actual_area_ha},
            )

    job.status = JobStatus.COMPLETED
    job.completed_at = utcnow()
    job.actual_area_ha = payload.actual_area_ha
    job.actual_volume_l = payload.actual_volume_l
    job.tank_refills = payload.tank_refills
    job.deviation_reason = payload.deviation_reason
    if payload.notes:
        job.notes = f"{job.notes}\n{payload.notes}" if job.notes else payload.notes
    if payload.weather:
        job.wind_speed_ms = payload.weather.wind_speed_ms or job.wind_speed_ms
        job.wind_direction_deg = payload.weather.wind_direction_deg or job.wind_direction_deg
        job.temperature_c = payload.weather.temperature_c or job.temperature_c
        job.humidity_pct = payload.weather.humidity_pct or job.humidity_pct
    job.updated_by_id = principal.id

    if job.drone_id:
        drone = db.get(Drone, job.drone_id)
        if drone and drone.status == DroneStatus.IN_USE:
            drone.status = DroneStatus.AVAILABLE
            if job.started_at and job.completed_at:
                hours = (job.completed_at - job.started_at).total_seconds() / 3600
                drone.total_flight_hours = round(drone.total_flight_hours + hours, 2)

    record = compliance.build_record(db, job)
    db.flush()

    followup_id: uuid.UUID | None = None
    remaining = (job.target_area_ha or 0) - payload.actual_area_ha
    if payload.create_followup_for_remainder and remaining > 0.05:
        organization = db.get(Organization, job.organization_id)
        followup = Job(
            organization_id=job.organization_id,
            code=_next_code(db, organization),  # type: ignore[arg-type]
            parcel_id=job.parcel_id,
            customer_id=job.customer_id,
            prescription_map_id=job.prescription_map_id,
            product_id=job.product_id,
            service_type=job.service_type,
            dose=job.dose,
            dose_unit=job.dose_unit,
            target_area_ha=round(remaining, 4),
            status=JobStatus.DRAFT,
            parcel_geometry_snapshot=job.parcel_geometry_snapshot,
            parcel_name_snapshot=job.parcel_name_snapshot,
            parent_job_id=job.id,
            notes=f"Superficie pendiente del trabajo {job.code}.",
            created_by_id=principal.id,
        )
        followup.total_volume_planned_l = _plan_volume(followup, None)
        db.add(followup)
        db.flush()
        followup_id = followup.id
        _log_event(db, followup, "created", principal, to_status=JobStatus.DRAFT)

    _log_event(
        db,
        job,
        "completed",
        principal,
        from_status=current,
        to_status=JobStatus.COMPLETED,
        data={
            "actual_area_ha": payload.actual_area_ha,
            "actual_volume_l": payload.actual_volume_l,
            "treatment_record_id": str(record.id),
            "followup_job_id": str(followup_id) if followup_id else None,
        },
    )

    # Tell the customer, and give them the register entry.
    if job.customer_id:
        client_users = (
            db.execute(
                select(User).where(User.customer_id == job.customer_id, User.deleted_at.is_(None))
            )
            .scalars()
            .all()
        )
        audit.notify_many(
            db,
            organization_id=job.organization_id,
            user_ids=[u.id for u in client_users],
            kind=NotificationKind.JOB_COMPLETED,
            title=f"Trabajo completado: {job.code}",
            body=f"{payload.actual_area_ha} ha tratadas en {job.parcel_name_snapshot or ''}",
            link=f"/app/registro/{record.id}",
        )
        for user in client_users:
            if user.notify_email:
                email.send(
                    user.email,
                    "job_completed",
                    {
                        "name": user.full_name,
                        "code": job.code,
                        "parcel": job.parcel_name_snapshot or "",
                        "completed": job.completed_at.strftime("%d/%m/%Y %H:%M"),
                        "area": payload.actual_area_ha,
                        "product": record.product_name,
                        "reentry": record.reentry_datetime.strftime("%d/%m/%Y %H:%M")
                        if record.reentry_datetime
                        else "No aplica",
                        "link": f"{settings.FRONTEND_URL}/app/registro/{record.id}",
                    },
                )

    audit.record(
        db,
        action=AuditAction.STATUS_CHANGE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo completado: {job.code} ({payload.actual_area_ha} ha)",
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/hold", response_model=JobOut)
def hold_job(
    job_id: uuid.UUID, payload: JobHoldRequest, principal: CurrentUser, db: DbSession
) -> JobOut:
    principal.require(Permission.JOB_EXECUTE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    jobstate.assert_transition(current, JobStatus.ON_HOLD)

    job.status_before_hold = current
    job.status = JobStatus.ON_HOLD
    job.hold_reason = payload.reason
    _log_event(
        db,
        job,
        "held",
        principal,
        from_status=current,
        to_status=JobStatus.ON_HOLD,
        reason=payload.reason,
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/resume", response_model=JobOut)
def resume_job(job_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> JobOut:
    principal.require(Permission.JOB_EXECUTE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    if current != JobStatus.ON_HOLD:
        raise ConflictError("El trabajo no está en espera.")

    target = JobStatus(job.status_before_hold or JobStatus.SCHEDULED)
    jobstate.assert_transition(current, target)
    job.status = target
    job.hold_reason = None
    job.status_before_hold = None

    _log_event(db, job, "resumed", principal, from_status=current, to_status=target)
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: uuid.UUID, payload: JobCancelRequest, principal: CurrentUser, db: DbSession
) -> JobOut:
    principal.require(Permission.JOB_WRITE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    jobstate.assert_transition(current, JobStatus.CANCELLED)

    job.status = JobStatus.CANCELLED
    job.cancel_reason = payload.reason
    job.cancel_note = payload.note
    job.updated_by_id = principal.id

    if job.drone_id:
        drone = db.get(Drone, job.drone_id)
        if drone and drone.status == DroneStatus.IN_USE:
            drone.status = DroneStatus.AVAILABLE

    _log_event(
        db,
        job,
        "cancelled",
        principal,
        from_status=current,
        to_status=JobStatus.CANCELLED,
        reason=f"{payload.reason.value}: {payload.note or ''}".strip(": "),
    )
    audit.record(
        db,
        action=AuditAction.STATUS_CHANGE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo cancelado: {job.code} ({payload.reason.value})",
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


@router.post("/{job_id}/verify", response_model=JobOut)
def verify_job(
    job_id: uuid.UUID, payload: JobStatusChange, principal: CurrentUser, db: DbSession
) -> JobOut:
    """Supervisor sign-off. After this the job is fully immutable."""
    principal.require(Permission.JOB_VERIFY)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)
    jobstate.assert_transition(current, JobStatus.VERIFIED)

    job.status = JobStatus.VERIFIED
    job.verified_at = utcnow()
    job.verified_by_id = principal.id

    _log_event(
        db,
        job,
        "verified",
        principal,
        from_status=current,
        to_status=JobStatus.VERIFIED,
        reason=payload.reason,
    )
    audit.record(
        db,
        action=AuditAction.STATUS_CHANGE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo verificado: {job.code}",
    )
    db.flush()
    db.refresh(job)
    return _detail(db, job)


# ----------------------------------------------------------------------- delete
@router.delete("/{job_id}", response_model=MessageResponse)
def delete_job(job_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    """Drafts are disposable. Completed work is evidence and can never be deleted."""
    principal.require(Permission.JOB_DELETE)
    job = _get_scoped(db, principal, job_id)
    current = JobStatus(job.status)

    if current.is_legally_locked:
        raise ConflictError(
            "Un trabajo completado forma parte del registro de tratamientos y no "
            "puede eliminarse. Use la cancelación o una rectificación del registro.",
            code="job_legally_locked",
        )
    if current not in (JobStatus.DRAFT, JobStatus.CANCELLED):
        raise ConflictError(
            "Solo se pueden eliminar trabajos en borrador o cancelados. "
            "Cancele el trabajo primero.",
            code="job_not_deletable",
            details={"status": current.value},
        )

    job.deleted_at = utcnow()
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=job.organization_id,
        entity_type="Job",
        entity_id=job.id,
        summary=f"Trabajo eliminado: {job.code}",
    )
    return MessageResponse(message="Trabajo eliminado.")


# ------------------------------------------------------------------ attachments
@router.post("/{job_id}/attachments", response_model=JobAttachmentOut, status_code=201)
def add_attachment(
    job_id: uuid.UUID, payload: JobAttachmentIn, principal: CurrentUser, db: DbSession
) -> JobAttachmentOut:
    principal.require(Permission.JOB_EXECUTE)
    job = _get_scoped(db, principal, job_id)

    attachment = JobAttachment(
        job_id=job.id, **payload.model_dump(), uploaded_by_id=principal.id, created_at=utcnow()
    )
    db.add(attachment)
    db.flush()

    out = JobAttachmentOut.model_validate(attachment)
    out.download_url = get_storage().presign_download(attachment.file_key, attachment.filename)
    return out


@router.delete("/{job_id}/attachments/{attachment_id}", response_model=MessageResponse)
def delete_attachment(
    job_id: uuid.UUID, attachment_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.JOB_WRITE)
    job = _get_scoped(db, principal, job_id)
    if JobStatus(job.status) == JobStatus.VERIFIED:
        raise ConflictError("Un trabajo verificado no admite cambios en sus adjuntos.")

    attachment = db.get(JobAttachment, attachment_id)
    if attachment is None or attachment.job_id != job_id:
        raise NotFoundError("Archivo no encontrado.")
    # An orphaned blob is swept separately; it must not block the delete.
    with contextlib.suppress(Exception):
        get_storage().delete_object(attachment.file_key)
    db.delete(attachment)
    return MessageResponse(message="Archivo eliminado.")


# ---------------------------------------------------------------------- export
@router.get("/export/csv")
def export_jobs(
    principal: CurrentUser,
    db: DbSession,
    job_status: list[JobStatus] | None = Query(None, alias="status"),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
) -> Response:
    principal.require(Permission.JOB_READ)

    stmt = select(Job)
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = active_only(stmt, Job)
    if job_status:
        stmt = stmt.where(Job.status.in_(job_status))
    if date_from:
        stmt = stmt.where(Job.scheduled_start >= date_from)
    if date_to:
        stmt = stmt.where(Job.scheduled_start <= date_to)

    jobs = list(db.execute(stmt.order_by(Job.code)).scalars().all())
    names = _names(db, jobs)
    rows = [
        exports.job_row(
            job,
            parcel_name=names["parcels"].get(job.parcel_id),
            product_name=names["products"].get(job.product_id) if job.product_id else None,
            operator_name=names["operators"].get(job.assigned_operator_id)
            if job.assigned_operator_id
            else None,
            drone_name=names["drones"].get(job.drone_id) if job.drone_id else None,
            customer_name=names["customers"].get(job.customer_id) if job.customer_id else None,
        )
        for job in jobs
    ]
    body = exports.to_csv(rows, exports.JOB_COLUMNS)
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="trabajos-{stamp}.csv"'},
    )
