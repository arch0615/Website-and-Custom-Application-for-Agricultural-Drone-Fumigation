"""Celery application and background tasks.

Long-running work — parsing a 50 MB shapefile, generating a season export,
sending digests — must never block a request.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings
from app.core.database import SessionLocal, utcnow
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)

celery_app = Celery(
    "agrodron",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=1800,
    task_soft_time_limit=1500,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    beat_schedule={
        "daily-operator-digest": {
            "task": "app.workers.celery_app.send_daily_digests",
            "schedule": crontab(hour=6, minute=0),
        },
        "check-compliance-alerts": {
            "task": "app.workers.celery_app.check_compliance_alerts",
            "schedule": crontab(hour=7, minute=0),
        },
        "flag-overdue-jobs": {
            "task": "app.workers.celery_app.flag_overdue_jobs",
            "schedule": crontab(minute="*/30"),
        },
        "purge-expired-tokens": {
            "task": "app.workers.celery_app.purge_expired_tokens",
            "schedule": crontab(hour=3, minute=30),
        },
    },
)

configure_logging()


@celery_app.task(bind=True, max_retries=3)
def parse_prescription_file(self: Any, prescription_id: str) -> dict[str, Any]:  # noqa: ARG001
    """Re-parse a prescription asynchronously (used for large uploads)."""
    from app.models.enums import PrescriptionStatus
    from app.models.parcel import Parcel
    from app.models.prescription import PrescriptionMap, PrescriptionZone
    from app.services import geo, prescription_parser
    from app.services.storage import get_storage

    with SessionLocal() as db:
        prescription = db.get(PrescriptionMap, uuid.UUID(prescription_id))
        if prescription is None:
            return {"status": "not_found"}

        parcel = db.get(Parcel, prescription.parcel_id)
        try:
            raw = get_storage().get_object(prescription.source_file_key or "")
            result = prescription_parser.parse(
                raw,
                prescription.source_filename or "archivo.geojson",
                parcel_geometry=geo.from_db(parcel.geometry) if parcel else None,
                rate_field=(prescription.field_mapping or {}).get("rate_field"),
            )
        except Exception as exc:
            prescription.status = PrescriptionStatus.FAILED
            prescription.parse_error = str(exc)
            db.commit()
            logger.warning(
                "prescription_parse_failed",
                extra={"prescription_id": prescription_id, "error": str(exc)},
            )
            return {"status": "failed", "error": str(exc)}

        db.query(PrescriptionZone).filter(
            PrescriptionZone.prescription_map_id == prescription.id
        ).delete(synchronize_session=False)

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

        prescription.status = PrescriptionStatus.READY
        prescription.parse_error = None
        prescription.rate_unit = result.rate_unit
        prescription.source_format = result.source_format
        prescription.zone_count = result.zone_count
        prescription.covered_area_ha = result.covered_area_ha
        prescription.total_volume = result.total_volume
        prescription.min_rate = result.min_rate
        prescription.max_rate = result.max_rate
        prescription.avg_rate = result.avg_rate
        if parcel and parcel.area_ha:
            prescription.coverage_pct = round(result.covered_area_ha / parcel.area_ha * 100, 2)
        db.commit()

        return {"status": "ready", "zones": result.zone_count}


@celery_app.task
def send_daily_digests() -> dict[str, int]:
    """Morning agenda to every operator with jobs scheduled today."""
    from sqlalchemy import select

    from app.models.enums import JobStatus, UserRole, UserStatus
    from app.models.identity import User
    from app.models.job import Job
    from app.services import email

    sent = 0
    with SessionLocal() as db:
        today_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)

        operators = (
            db.execute(
                select(User).where(
                    User.role == UserRole.OPERATOR,
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                    User.notify_digest.is_(True),
                )
            )
            .scalars()
            .all()
        )

        for operator in operators:
            jobs = (
                db.execute(
                    select(Job).where(
                        Job.assigned_operator_id == operator.id,
                        Job.status.in_([JobStatus.SCHEDULED, JobStatus.IN_PROGRESS]),
                        Job.scheduled_start.between(today_start, today_end),
                        Job.deleted_at.is_(None),
                    )
                )
                .scalars()
                .all()
            )
            if not jobs:
                continue

            first = jobs[0]
            if email.send(
                operator.email,
                "job_assigned",
                {
                    "name": operator.full_name,
                    "code": f"{len(jobs)} trabajo(s) hoy — empezando por {first.code}",
                    "parcel": first.parcel_name_snapshot or "",
                    "scheduled": first.scheduled_start.strftime("%H:%M")
                    if first.scheduled_start
                    else "",
                    "product": "—",
                    "area": sum(j.target_area_ha for j in jobs),
                    "link": f"{settings.FRONTEND_URL}/app/campo",
                },
            ):
                sent += 1

    logger.info("daily_digests_sent", extra={"count": sent})
    return {"sent": sent}


@celery_app.task
def check_compliance_alerts() -> dict[str, int]:
    """Notify admins about expiring licences and overdue maintenance."""
    from sqlalchemy import select

    from app.models.catalog import Drone
    from app.models.enums import DroneStatus, NotificationKind, UserRole, UserStatus
    from app.models.identity import OperatorProfile, Organization, User
    from app.services import audit

    created = 0
    with SessionLocal() as db:
        today = date.today()
        horizon = today + timedelta(days=30)

        organizations = (
            db.execute(select(Organization).where(Organization.deleted_at.is_(None)))
            .scalars()
            .all()
        )

        for organization in organizations:
            admins = (
                db.execute(
                    select(User).where(
                        User.organization_id == organization.id,
                        User.role == UserRole.ORG_ADMIN,
                        User.status == UserStatus.ACTIVE,
                        User.deleted_at.is_(None),
                    )
                )
                .scalars()
                .all()
            )
            if not admins:
                continue
            admin_ids = [a.id for a in admins]

            expiring = db.execute(
                select(User, OperatorProfile)
                .join(OperatorProfile, OperatorProfile.user_id == User.id)
                .where(
                    User.organization_id == organization.id,
                    User.deleted_at.is_(None),
                    OperatorProfile.licence_expiry.is_not(None),
                    OperatorProfile.licence_expiry <= horizon,
                )
            ).all()
            for user, profile in expiring:
                audit.notify_many(
                    db,
                    organization_id=organization.id,
                    user_ids=admin_ids,
                    kind=NotificationKind.LICENCE_EXPIRING,
                    title=f"Licencia próxima a caducar: {user.full_name}",
                    body=f"Caduca el {profile.licence_expiry:%d/%m/%Y}",
                    link=f"/app/usuarios/{user.id}",
                )
                created += len(admin_ids)

            due = (
                db.execute(
                    select(Drone).where(
                        Drone.organization_id == organization.id,
                        Drone.deleted_at.is_(None),
                        Drone.status != DroneStatus.RETIRED,
                        Drone.maintenance_due_at.is_not(None),
                        Drone.maintenance_due_at <= today,
                    )
                )
                .scalars()
                .all()
            )
            for drone in due:
                audit.notify_many(
                    db,
                    organization_id=organization.id,
                    user_ids=admin_ids,
                    kind=NotificationKind.MAINTENANCE_DUE,
                    title=f"Mantenimiento pendiente: {drone.name}",
                    body=f"Vencido el {drone.maintenance_due_at:%d/%m/%Y}",
                    link=f"/app/drones/{drone.id}",
                )
                created += len(admin_ids)

        db.commit()

    logger.info("compliance_alerts_created", extra={"count": created})
    return {"notifications": created}


@celery_app.task
def flag_overdue_jobs() -> dict[str, int]:
    """Notify assignees when a scheduled job passes its start time."""
    from sqlalchemy import select

    from app.models.enums import JobStatus, NotificationKind
    from app.models.job import Job
    from app.services import audit

    flagged = 0
    with SessionLocal() as db:
        cutoff = utcnow() - timedelta(hours=2)
        jobs = (
            db.execute(
                select(Job).where(
                    Job.status == JobStatus.SCHEDULED,
                    Job.scheduled_start < cutoff,
                    Job.assigned_operator_id.is_not(None),
                    Job.deleted_at.is_(None),
                )
            )
            .scalars()
            .all()
        )
        for job in jobs:
            audit.notify(
                db,
                organization_id=job.organization_id,
                user_id=job.assigned_operator_id,  # type: ignore[arg-type]
                kind=NotificationKind.JOB_OVERDUE,
                title=f"Trabajo vencido: {job.code}",
                body=f"Estaba previsto para {job.scheduled_start:%d/%m %H:%M}",
                link=f"/app/trabajos/{job.id}",
            )
            flagged += 1
        db.commit()

    return {"flagged": flagged}


@celery_app.task
def purge_expired_tokens() -> dict[str, int]:
    """Housekeeping: drop refresh and reset tokens that can no longer be used."""
    from app.models.identity import PasswordResetToken, RefreshToken

    with SessionLocal() as db:
        now = utcnow()
        refresh = (
            db.query(RefreshToken)
            .filter(RefreshToken.expires_at < now - timedelta(days=30))
            .delete(synchronize_session=False)
        )
        resets = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.expires_at < now - timedelta(days=7))
            .delete(synchronize_session=False)
        )
        db.commit()

    return {"refresh_tokens": int(refresh), "reset_tokens": int(resets)}
