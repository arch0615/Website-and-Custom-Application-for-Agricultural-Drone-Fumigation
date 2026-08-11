"""Regulatory guardrails and treatment-register construction.

Aerial application of plant protection products is a regulated activity. These
checks run before a job may start, and the register they feed is the artefact
an inspection asks for.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import ComplianceError
from app.models.catalog import Drone, Product
from app.models.compliance import TreatmentRecord
from app.models.crm import Customer
from app.models.enums import ZoneKind
from app.models.identity import Organization, User
from app.models.job import Job
from app.models.parcel import Parcel, ParcelZone
from app.services import geo


@dataclass(slots=True)
class ComplianceCheck:
    """Result of the pre-flight assessment: blockers stop the job, warnings don't."""

    blockers: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.blockers

    def block(self, code: str, message: str) -> None:
        self.blockers.append({"code": code, "message": message})

    def warn(self, code: str, message: str) -> None:
        self.warnings.append({"code": code, "message": message})

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "blockers": self.blockers, "warnings": self.warnings}

    def raise_if_blocked(self) -> None:
        if self.blockers:
            raise ComplianceError(
                self.blockers[0]["message"],
                details={"blockers": self.blockers, "warnings": self.warnings},
            )


def preflight(
    db: Session,
    job: Job,
    *,
    organization: Organization,
    on_date: date | None = None,
    wind_speed_ms: float | None = None,
    wind_override_reason: str | None = None,
) -> ComplianceCheck:
    """Every condition that must hold before spraying may begin."""
    check = ComplianceCheck()
    when = on_date or date.today()

    operator = db.get(User, job.assigned_operator_id) if job.assigned_operator_id else None
    product = db.get(Product, job.product_id) if job.product_id else None
    drone = db.get(Drone, job.drone_id) if job.drone_id else None
    parcel = db.get(Parcel, job.parcel_id)

    # --- Operator certification -------------------------------------------------
    if operator is None:
        check.block("no_operator", "El trabajo no tiene operador asignado.")
    else:
        profile = operator.operator_profile
        if profile is None or not profile.licence_number:
            check.block(
                "operator_no_licence",
                f"{operator.full_name} no tiene registrado un número de licencia (ROPO).",
            )
        elif profile.licence_expiry is None:
            check.warn(
                "operator_licence_no_expiry",
                f"La licencia de {operator.full_name} no tiene fecha de caducidad registrada.",
            )
        elif not profile.licence_valid_on(when):
            check.block(
                "operator_licence_expired",
                f"La licencia de {operator.full_name} caducó el {profile.licence_expiry:%d/%m/%Y}.",
            )
        elif profile.licence_expiry - when <= timedelta(days=30):
            check.warn(
                "operator_licence_expiring",
                f"La licencia de {operator.full_name} caduca el {profile.licence_expiry:%d/%m/%Y}.",
            )

    # --- Product authorization --------------------------------------------------
    if product is None:
        check.warn("no_product", "El trabajo no tiene producto fitosanitario asignado.")
    else:
        if not product.aerial_application_allowed:
            check.block(
                "product_not_aerial",
                f"'{product.commercial_name}' no está autorizado para aplicación aérea.",
            )
        if not product.registration_number:
            check.block(
                "product_no_registration",
                f"'{product.commercial_name}' no tiene número de registro; "
                "no puede constar en el registro de tratamientos.",
            )
        if parcel and not product.allows_crop(parcel.crop_type):
            check.block(
                "product_crop_not_authorized",
                f"'{product.commercial_name}' no está autorizado para el cultivo "
                f"'{parcel.crop_type or 'sin especificar'}'.",
            )
        if job.dose is not None and not product.dose_in_range(job.dose):
            check.block(
                "dose_out_of_range",
                f"La dosis {job.dose} está fuera del rango autorizado "
                f"({product.min_dose}–{product.max_dose} {product.dose_unit}).",
            )
        if parcel and parcel.expected_harvest_date and product.pre_harvest_interval_days:
            earliest = when + timedelta(days=product.pre_harvest_interval_days)
            if parcel.expected_harvest_date < earliest:
                check.block(
                    "phi_conflict",
                    f"El plazo de seguridad ({product.pre_harvest_interval_days} días) "
                    f"supera la fecha de recolección prevista "
                    f"({parcel.expected_harvest_date:%d/%m/%Y}).",
                )

    # --- Equipment --------------------------------------------------------------
    if drone is None:
        check.warn("no_drone", "El trabajo no tiene dron asignado.")
    else:
        if str(drone.status) == "MAINTENANCE":
            check.block("drone_in_maintenance", f"El dron '{drone.name}' está en mantenimiento.")
        if str(drone.status) == "RETIRED":
            check.block("drone_retired", f"El dron '{drone.name}' está dado de baja.")
        if drone.maintenance_due_at and drone.maintenance_due_at <= when:
            check.warn(
                "drone_maintenance_due",
                f"El dron '{drone.name}' tiene mantenimiento pendiente desde "
                f"{drone.maintenance_due_at:%d/%m/%Y}.",
            )
        if drone.insurance_expiry and drone.insurance_expiry < when:
            check.block(
                "drone_insurance_expired",
                f"El seguro del dron '{drone.name}' caducó el {drone.insurance_expiry:%d/%m/%Y}.",
            )
        if (
            drone.tank_capacity_l
            and job.total_volume_planned_l
            and job.total_volume_planned_l > drone.tank_capacity_l
        ):
            refills = int(job.total_volume_planned_l / drone.tank_capacity_l)
            check.warn(
                "tank_refills_needed",
                f"El volumen planificado requiere al menos {refills} recarga(s) de depósito.",
            )

    # --- Weather ----------------------------------------------------------------
    limit = organization.wind_speed_limit_ms
    if wind_speed_ms is not None and wind_speed_ms > limit:
        if wind_override_reason:
            check.warn(
                "wind_override",
                f"Viento {wind_speed_ms} m/s por encima del límite ({limit} m/s). "
                f"Excepción justificada: {wind_override_reason}",
            )
        else:
            check.block(
                "wind_above_limit",
                f"La velocidad del viento ({wind_speed_ms} m/s) supera el límite "
                f"operativo ({limit} m/s). Se requiere justificación para continuar.",
            )

    return check


def sprayable_area_ha(db: Session, parcel: Parcel) -> tuple[float, dict[str, Any]]:
    """Parcel area minus buffer and exclusion zones, with the setbacks applied."""
    geom = geo.from_db(parcel.geometry)
    if geom is None:
        return 0.0, {}

    zones = (
        db.query(ParcelZone)
        .filter(
            ParcelZone.parcel_id == parcel.id,
            ParcelZone.kind.in_([ZoneKind.BUFFER, ZoneKind.EXCLUSION]),
        )
        .all()
    )
    if not zones:
        return parcel.area_ha, {}

    shapes = [g for g in (geo.from_db(z.geometry) for z in zones) if g is not None]
    sprayable = geo.subtract_zones(geom, shapes)
    applied = {
        (z.name or str(z.kind)): {
            "kind": str(z.kind),
            "distance_m": z.buffer_distance_m,
            "area_ha": z.area_ha,
            "reason": z.reason,
        }
        for z in zones
    }
    return geo.area_hectares(sprayable), applied


def _canonical_instant(value: datetime | None) -> str | None:
    """Timestamps come back from PostgreSQL in the server's local zone, so the
    same instant would otherwise hash differently before and after a round trip.
    Normalising to UTC makes the hash depend on the instant, not the session."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC).isoformat()
    return value.astimezone(UTC).isoformat()


def _canonical_number(value: float | int | None, places: int = 6) -> float | None:
    """Guard against float representation drift across the driver boundary."""
    return None if value is None else round(float(value), places)


def compute_hash(record: TreatmentRecord) -> str:
    """SHA-256 over the canonical serialization of the legally relevant fields."""
    payload = {
        "job_code": record.job_code,
        "parcel_name": record.parcel_name,
        "parcel_cadastral_ref": record.parcel_cadastral_ref,
        "crop": record.crop,
        "treated_area_ha": _canonical_number(record.treated_area_ha),
        "product_name": record.product_name,
        "registration_number": record.registration_number,
        "active_ingredient": record.active_ingredient,
        "dose": _canonical_number(record.dose),
        "dose_unit": str(record.dose_unit),
        "total_quantity_applied": _canonical_number(record.total_quantity_applied),
        "target_pest": record.target_pest,
        "application_method": record.application_method,
        "operator_name": record.operator_name,
        "operator_licence_number": record.operator_licence_number,
        "drone_registration": record.drone_registration,
        "start_at": _canonical_instant(record.start_at),
        "end_at": _canonical_instant(record.end_at),
        "wind_speed_ms": _canonical_number(record.wind_speed_ms),
        "wind_direction_deg": _canonical_number(record.wind_direction_deg),
        "temperature_c": _canonical_number(record.temperature_c),
        "humidity_pct": _canonical_number(record.humidity_pct),
        "buffer_distances_applied": record.buffer_distances_applied,
        "pre_harvest_interval_days": record.pre_harvest_interval_days,
        "reentry_datetime": _canonical_instant(record.reentry_datetime),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_record(db: Session, job: Job) -> TreatmentRecord:
    """Assemble the register entry from the completed job. Called automatically;
    there is no manual create path."""
    parcel = db.get(Parcel, job.parcel_id)
    product = db.get(Product, job.product_id) if job.product_id else None
    operator = db.get(User, job.assigned_operator_id) if job.assigned_operator_id else None
    drone = db.get(Drone, job.drone_id) if job.drone_id else None
    customer = db.get(Customer, job.customer_id) if job.customer_id else None

    treated_area = job.actual_area_ha or job.target_area_ha
    _, buffers = sprayable_area_ha(db, parcel) if parcel else (0.0, {})

    end_at = job.completed_at or utcnow()
    reentry_at = None
    if product and product.reentry_interval_hours:
        reentry_at = end_at + timedelta(hours=product.reentry_interval_hours)
    harvest_from = None
    if product and product.pre_harvest_interval_days:
        harvest_from = end_at + timedelta(days=product.pre_harvest_interval_days)

    total_applied = job.actual_volume_l
    if total_applied is None and job.dose is not None:
        total_applied = round(job.dose * treated_area, 2)

    profile = operator.operator_profile if operator else None
    licence_expiry = None
    if profile and profile.licence_expiry:
        licence_expiry = datetime.combine(profile.licence_expiry, datetime.min.time(), tzinfo=UTC)

    record = TreatmentRecord(
        organization_id=job.organization_id,
        job_id=job.id,
        parcel_id=job.parcel_id,
        customer_id=job.customer_id,
        job_code=job.code,
        parcel_name=parcel.name if parcel else (job.parcel_name_snapshot or "—"),
        parcel_cadastral_ref=parcel.cadastral_ref if parcel else None,
        parcel_municipality=parcel.municipality if parcel else None,
        parcel_province=parcel.province if parcel else None,
        parcel_geometry_snapshot=job.parcel_geometry_snapshot
        or (parcel.geometry if parcel else None),
        customer_name=customer.name if customer else None,
        crop=parcel.crop_type if parcel else None,
        crop_variety=parcel.crop_variety if parcel else None,
        treated_area_ha=treated_area,
        product_name=product.commercial_name if product else "No especificado",
        registration_number=product.registration_number if product else None,
        active_ingredient=product.active_ingredient if product else None,
        dose=job.dose,
        dose_unit=job.dose_unit,
        total_quantity_applied=total_applied,
        target_pest=job.target_pest,
        application_method="AERIAL_UAS",
        operator_name=operator.full_name if operator else None,
        operator_licence_number=profile.licence_number if profile else None,
        operator_licence_expiry=licence_expiry,
        drone_model=drone.model if drone else None,
        drone_registration=drone.registration_number if drone else None,
        start_at=job.started_at or end_at,
        end_at=end_at,
        wind_speed_ms=job.wind_speed_ms,
        wind_direction_deg=job.wind_direction_deg,
        temperature_c=job.temperature_c,
        humidity_pct=job.humidity_pct,
        buffer_distances_applied=buffers,
        pre_harvest_interval_days=product.pre_harvest_interval_days if product else None,
        reentry_interval_hours=product.reentry_interval_hours if product else None,
        reentry_datetime=reentry_at,
        harvest_allowed_from=harvest_from,
        notes=job.deviation_reason,
    )
    record.record_hash = compute_hash(record)
    db.add(record)
    return record


def amend(
    db: Session,
    original: TreatmentRecord,
    changes: dict[str, Any],
    reason: str,
    actor: User,  # noqa: ARG001 - kept for the audit signature
) -> TreatmentRecord:
    """Corrections never overwrite. A new record supersedes the previous one and
    links back to it, so the full history stays inspectable."""
    if not reason or len(reason.strip()) < 10:
        raise ComplianceError(
            "Una rectificación requiere un motivo explícito de al menos 10 caracteres.",
            code="amendment_reason_required",
        )

    data = {
        column.name: getattr(original, column.name)
        for column in TreatmentRecord.__table__.columns
        if column.name
        not in {
            "id",
            "created_at",
            "updated_at",
            "signed_at",
            "signed_by_id",
            "signed_by_name",
            "record_hash",
            "amended_from_id",
            "amendment_reason",
            "superseded_at",
        }
    }
    data.update({k: v for k, v in changes.items() if k in data})

    amended = TreatmentRecord(
        **data,
        amended_from_id=original.id,
        amendment_reason=reason.strip(),
    )
    amended.record_hash = compute_hash(amended)
    original.superseded_at = utcnow()

    db.add(amended)
    return amended


def sign(record: TreatmentRecord, actor: User) -> TreatmentRecord:
    if record.signed_at is not None:
        raise ComplianceError(
            "El registro ya está firmado. Use una rectificación para corregirlo.",
            code="already_signed",
        )
    record.record_hash = compute_hash(record)
    record.signed_by_id = actor.id
    record.signed_by_name = actor.full_name
    record.signed_at = utcnow()
    return record


def verify_integrity(record: TreatmentRecord) -> bool:
    """True when the stored hash still matches the current field values."""
    return record.record_hash == compute_hash(record)


def next_reference(prefix: str, sequence: int, year: int | None = None) -> str:
    year = year or datetime.now(UTC).year
    return f"{prefix}-{year}-{sequence:04d}"


def new_lead_reference() -> str:
    return f"REF-{datetime.now(UTC):%Y%m}-{uuid.uuid4().hex[:6].upper()}"
