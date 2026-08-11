"""Dashboard metrics, role-aware, every tile drillable to its underlying list."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import Select, func, select

from app.api.deps import CurrentUser, DbSession, scope_to_tenant
from app.core.database import utcnow
from app.core.permissions import Permission
from app.models.catalog import Drone, Product
from app.models.compliance import TreatmentRecord
from app.models.crm import Lead
from app.models.enums import DroneStatus, JobStatus, LeadStatus, UserStatus
from app.models.identity import OperatorProfile, User
from app.models.job import Job
from app.models.parcel import Parcel
from app.schemas.content import BreakdownItem, DashboardResponse, MetricTile, SeriesPoint

router = APIRouter(prefix="/metrics", tags=["metrics"])

OPEN_STATUSES = [JobStatus.DRAFT, JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.ON_HOLD]
DONE_STATUSES = [JobStatus.COMPLETED, JobStatus.VERIFIED]

STATUS_LABELS = {
    JobStatus.DRAFT: "Borrador",
    JobStatus.SCHEDULED: "Programado",
    JobStatus.IN_PROGRESS: "En ejecución",
    JobStatus.ON_HOLD: "En espera",
    JobStatus.COMPLETED: "Completado",
    JobStatus.VERIFIED: "Verificado",
    JobStatus.CANCELLED: "Cancelado",
}


def _scoped(principal: CurrentUser, model: Any) -> Select[Any]:
    stmt = select(model)
    return scope_to_tenant(stmt, model, principal)


def _count(db: DbSession, principal: CurrentUser, model: Any, *conditions: Any) -> int:
    stmt = select(func.count(model.id))
    stmt = scope_to_tenant(stmt, model, principal)
    if hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))
    for condition in conditions:
        stmt = stmt.where(condition)
    return int(db.execute(stmt).scalar_one())


def _sum(db: DbSession, principal: CurrentUser, model: Any, column: Any, *conditions: Any) -> float:
    stmt = select(func.coalesce(func.sum(column), 0.0))
    stmt = scope_to_tenant(stmt, model, principal)
    if hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))
    for condition in conditions:
        stmt = stmt.where(condition)
    return round(float(db.execute(stmt).scalar_one()), 2)


def _delta_pct(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(
    principal: CurrentUser,
    db: DbSession,
    days: int = Query(30, ge=1, le=365),
) -> DashboardResponse:
    principal.require(Permission.METRICS_READ)

    now = utcnow()
    period_start = now - timedelta(days=days)
    previous_start = period_start - timedelta(days=days)

    # ------------------------------------------------------------------ tiles
    completed_now = _count(
        db, principal, Job, Job.status.in_(DONE_STATUSES), Job.completed_at >= period_start
    )
    completed_prev = _count(
        db,
        principal,
        Job,
        Job.status.in_(DONE_STATUSES),
        Job.completed_at >= previous_start,
        Job.completed_at < period_start,
    )
    hectares_now = _sum(
        db,
        principal,
        Job,
        func.coalesce(Job.actual_area_ha, Job.target_area_ha),
        Job.status.in_(DONE_STATUSES),
        Job.completed_at >= period_start,
    )
    hectares_prev = _sum(
        db,
        principal,
        Job,
        func.coalesce(Job.actual_area_ha, Job.target_area_ha),
        Job.status.in_(DONE_STATUSES),
        Job.completed_at >= previous_start,
        Job.completed_at < period_start,
    )
    volume_now = _sum(
        db,
        principal,
        Job,
        func.coalesce(Job.actual_volume_l, Job.total_volume_planned_l),
        Job.status.in_(DONE_STATUSES),
        Job.completed_at >= period_start,
    )

    open_jobs = _count(db, principal, Job, Job.status.in_(OPEN_STATUSES))
    overdue_jobs = _count(
        db,
        principal,
        Job,
        Job.status.in_([JobStatus.SCHEDULED, JobStatus.DRAFT]),
        Job.scheduled_start < now,
    )
    upcoming_week = _count(
        db,
        principal,
        Job,
        Job.status == JobStatus.SCHEDULED,
        Job.scheduled_start.between(now, now + timedelta(days=7)),
    )
    parcels_total = _count(db, principal, Parcel)
    managed_area = _sum(db, principal, Parcel, Parcel.area_ha)

    tiles = [
        MetricTile(
            key="hectares_treated",
            label="Hectáreas tratadas",
            value=hectares_now,
            unit="ha",
            delta_pct=_delta_pct(hectares_now, hectares_prev),
            trend="up" if hectares_now >= hectares_prev else "down",
            link="/app/trabajos?status=COMPLETED",
        ),
        MetricTile(
            key="jobs_completed",
            label="Trabajos completados",
            value=completed_now,
            delta_pct=_delta_pct(completed_now, completed_prev),
            trend="up" if completed_now >= completed_prev else "down",
            link="/app/trabajos?status=COMPLETED",
        ),
        MetricTile(
            key="jobs_open",
            label="Trabajos abiertos",
            value=open_jobs,
            link="/app/trabajos?status=SCHEDULED&status=IN_PROGRESS",
        ),
        MetricTile(
            key="jobs_overdue",
            label="Trabajos vencidos",
            value=overdue_jobs,
            link="/app/trabajos?overdue=true",
        ),
        MetricTile(
            key="jobs_upcoming",
            label="Próximos 7 días",
            value=upcoming_week,
            link="/app/trabajos?status=SCHEDULED",
        ),
        MetricTile(
            key="volume_applied",
            label="Producto aplicado",
            value=volume_now,
            unit="L",
        ),
        MetricTile(
            key="parcels",
            label="Parcelas gestionadas",
            value=parcels_total,
            link="/app/parcelas",
        ),
        MetricTile(
            key="managed_area",
            label="Superficie gestionada",
            value=managed_area,
            unit="ha",
            link="/app/parcelas",
        ),
    ]

    if principal.can(Permission.LEAD_READ):
        new_leads = _count(db, principal, Lead, Lead.created_at >= period_start)
        won_leads = _count(
            db, principal, Lead, Lead.status == LeadStatus.WON, Lead.created_at >= period_start
        )
        tiles.append(
            MetricTile(
                key="leads_new",
                label="Solicitudes recibidas",
                value=new_leads,
                delta_pct=round(won_leads / new_leads * 100, 1) if new_leads else None,
                link="/app/solicitudes",
            )
        )

    # ---------------------------------------------------------- jobs over time
    bucket = func.date_trunc("day" if days <= 60 else "week", Job.completed_at)
    stmt = select(
        bucket.label("bucket"),
        func.count(Job.id),
        func.coalesce(func.sum(func.coalesce(Job.actual_area_ha, Job.target_area_ha)), 0.0),
    )
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = (
        stmt.where(
            Job.deleted_at.is_(None),
            Job.status.in_(DONE_STATUSES),
            Job.completed_at >= period_start,
        )
        .group_by("bucket")
        .order_by("bucket")
    )
    jobs_over_time = [
        SeriesPoint(
            label=row[0].strftime("%d/%m") if row[0] else "—",
            value=float(row[1]),
            secondary=round(float(row[2]), 2),
        )
        for row in db.execute(stmt).all()
    ]

    # ------------------------------------------------------- hectares by crop
    stmt = select(
        func.coalesce(Parcel.crop_type, "Sin especificar"),
        func.coalesce(func.sum(func.coalesce(Job.actual_area_ha, Job.target_area_ha)), 0.0),
    ).join(Parcel, Parcel.id == Job.parcel_id)
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = (
        stmt.where(
            Job.deleted_at.is_(None),
            Job.status.in_(DONE_STATUSES),
            Job.completed_at >= period_start,
        )
        .group_by(Parcel.crop_type)
        .order_by(func.sum(func.coalesce(Job.actual_area_ha, Job.target_area_ha)).desc())
        .limit(10)
    )
    crop_rows = db.execute(stmt).all()
    crop_total = sum(float(r[1]) for r in crop_rows) or 1.0
    hectares_by_crop = [
        BreakdownItem(
            key=str(r[0]),
            label=str(r[0]),
            value=round(float(r[1]), 2),
            pct=round(float(r[1]) / crop_total * 100, 1),
        )
        for r in crop_rows
    ]

    # --------------------------------------------------------- jobs by status
    stmt = select(Job.status, func.count(Job.id))
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = stmt.where(Job.deleted_at.is_(None)).group_by(Job.status)
    status_rows = db.execute(stmt).all()
    status_total = sum(int(r[1]) for r in status_rows) or 1
    jobs_by_status = [
        BreakdownItem(
            key=str(r[0]),
            label=STATUS_LABELS.get(JobStatus(r[0]), str(r[0])),
            value=float(r[1]),
            pct=round(int(r[1]) / status_total * 100, 1),
        )
        for r in status_rows
    ]

    # ------------------------------------------------------ volume by product
    stmt = (
        select(
            func.coalesce(Product.commercial_name, "Sin producto"),
            func.coalesce(func.sum(TreatmentRecord.total_quantity_applied), 0.0),
        )
        .select_from(TreatmentRecord)
        .join(
            Product,
            Product.registration_number == TreatmentRecord.registration_number,
            isouter=True,
        )
    )
    stmt = scope_to_tenant(stmt, TreatmentRecord, principal)
    stmt = (
        stmt.where(
            TreatmentRecord.superseded_at.is_(None),
            TreatmentRecord.start_at >= period_start,
        )
        .group_by(Product.commercial_name)
        .order_by(func.sum(TreatmentRecord.total_quantity_applied).desc())
        .limit(10)
    )
    volume_by_product = [
        BreakdownItem(key=str(r[0]), label=str(r[0]), value=round(float(r[1]), 2))
        for r in db.execute(stmt).all()
    ]

    # ------------------------------------------------------ operator activity
    stmt = select(User.full_name, func.count(Job.id)).join(
        User, User.id == Job.assigned_operator_id
    )
    stmt = scope_to_tenant(stmt, Job, principal)
    stmt = (
        stmt.where(
            Job.deleted_at.is_(None),
            Job.status.in_(DONE_STATUSES),
            Job.completed_at >= period_start,
        )
        .group_by(User.full_name)
        .order_by(func.count(Job.id).desc())
        .limit(10)
    )
    operator_performance = [
        BreakdownItem(key=str(r[0]), label=str(r[0]), value=float(r[1]))
        for r in db.execute(stmt).all()
    ]

    # -------------------------------------------------------- upcoming agenda
    stmt = (
        _scoped(principal, Job)
        .where(
            Job.deleted_at.is_(None),
            Job.status.in_([JobStatus.SCHEDULED, JobStatus.IN_PROGRESS]),
            Job.scheduled_start.is_not(None),
            Job.scheduled_start >= now - timedelta(days=1),
        )
        .order_by(Job.scheduled_start)
        .limit(8)
    )
    upcoming = [
        {
            "id": str(job.id),
            "code": job.code,
            "parcel": job.parcel_name_snapshot,
            "status": job.status,
            "scheduled_start": job.scheduled_start.isoformat() if job.scheduled_start else None,
            "area_ha": job.target_area_ha,
        }
        for job in db.execute(stmt).scalars().all()
    ]

    return DashboardResponse(
        tiles=tiles,
        jobs_over_time=jobs_over_time,
        hectares_by_crop=hectares_by_crop,
        jobs_by_status=jobs_by_status,
        volume_by_product=volume_by_product,
        operator_performance=operator_performance,
        upcoming_jobs=upcoming,
        alerts=_alerts(db, principal),
        generated_at=now,
    )


def _alerts(db: DbSession, principal: CurrentUser) -> list[dict]:
    """Everything that needs a human decision soon."""
    if principal.is_client:
        return []

    alerts: list[dict] = []
    today = date.today()
    soon = today + timedelta(days=30)

    stmt = (
        select(User, OperatorProfile)
        .join(OperatorProfile, OperatorProfile.user_id == User.id)
        .where(
            User.organization_id == principal.organization_id,
            User.deleted_at.is_(None),
            User.status == UserStatus.ACTIVE,
            OperatorProfile.licence_expiry.is_not(None),
            OperatorProfile.licence_expiry <= soon,
        )
    )
    for user, profile in db.execute(stmt).all():
        expired = profile.licence_expiry < today
        alerts.append(
            {
                "kind": "licence_expiry",
                "severity": "high" if expired else "medium",
                "message": (
                    f"La licencia de {user.full_name} "
                    f"{'caducó' if expired else 'caduca'} el "
                    f"{profile.licence_expiry:%d/%m/%Y}."
                ),
                "link": f"/app/usuarios/{user.id}",
            }
        )

    drone_stmt = select(Drone).where(
        Drone.organization_id == principal.organization_id,
        Drone.deleted_at.is_(None),
        Drone.status != DroneStatus.RETIRED,
    )
    for drone in db.execute(drone_stmt).scalars().all():
        if drone.maintenance_due_at and drone.maintenance_due_at <= today:
            alerts.append(
                {
                    "kind": "maintenance_due",
                    "severity": "medium",
                    "message": f"El dron '{drone.name}' tiene mantenimiento pendiente.",
                    "link": f"/app/drones/{drone.id}",
                }
            )
        if drone.insurance_expiry and drone.insurance_expiry < today:
            alerts.append(
                {
                    "kind": "insurance_expired",
                    "severity": "high",
                    "message": f"El seguro del dron '{drone.name}' está caducado.",
                    "link": f"/app/drones/{drone.id}",
                }
            )

    unsigned = _count(
        db,
        principal,
        TreatmentRecord,
        TreatmentRecord.signed_at.is_(None),
        TreatmentRecord.superseded_at.is_(None),
    )
    if unsigned:
        alerts.append(
            {
                "kind": "unsigned_records",
                "severity": "medium",
                "message": f"{unsigned} registro(s) de tratamiento pendientes de firma.",
                "link": "/app/registro?signed=false",
            }
        )

    overdue = _count(
        db,
        principal,
        Job,
        Job.status.in_([JobStatus.SCHEDULED, JobStatus.DRAFT]),
        Job.scheduled_start < utcnow(),
    )
    if overdue:
        alerts.append(
            {
                "kind": "overdue_jobs",
                "severity": "medium",
                "message": f"{overdue} trabajo(s) han superado su fecha prevista.",
                "link": "/app/trabajos?overdue=true",
            }
        )

    return alerts


@router.get("/summary")
def summary(principal: CurrentUser, db: DbSession) -> dict:
    """Compact counters for the top bar and mobile header."""
    principal.require(Permission.METRICS_READ)
    return {
        "open_jobs": _count(db, principal, Job, Job.status.in_(OPEN_STATUSES)),
        "today_jobs": _count(
            db,
            principal,
            Job,
            Job.status.in_([JobStatus.SCHEDULED, JobStatus.IN_PROGRESS]),
            func.date(Job.scheduled_start) == date.today(),
        ),
        "parcels": _count(db, principal, Parcel),
        "managed_area_ha": _sum(db, principal, Parcel, Parcel.area_ha),
        "unsigned_records": _count(
            db,
            principal,
            TreatmentRecord,
            TreatmentRecord.signed_at.is_(None),
            TreatmentRecord.superseded_at.is_(None),
        ),
    }


@router.get("/public")
def public_stats(db: DbSession) -> dict:
    """Aggregate, non-identifying figures for the marketing site."""
    total_area = db.execute(
        select(func.coalesce(func.sum(TreatmentRecord.treated_area_ha), 0.0))
    ).scalar_one()
    total_jobs = db.execute(
        select(func.count(Job.id)).where(Job.status.in_(DONE_STATUSES), Job.deleted_at.is_(None))
    ).scalar_one()
    total_parcels = db.execute(
        select(func.count(Parcel.id)).where(Parcel.deleted_at.is_(None))
    ).scalar_one()

    return {
        "hectares_treated": round(float(total_area), 0),
        "jobs_completed": int(total_jobs),
        "parcels_managed": int(total_parcels),
    }
