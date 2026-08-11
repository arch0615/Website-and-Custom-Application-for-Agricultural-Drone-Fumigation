"""The job state machine, enforced server-side.

The UI may hide buttons, but this table is the only thing that decides whether
a transition is legal. Illegal transitions return 409 with the allowed set.
"""

from __future__ import annotations

from app.core.errors import ConflictError
from app.models.enums import JobStatus

# from_status -> allowed to_status
TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.DRAFT: {JobStatus.SCHEDULED, JobStatus.CANCELLED},
    JobStatus.SCHEDULED: {
        JobStatus.IN_PROGRESS,
        JobStatus.ON_HOLD,
        JobStatus.CANCELLED,
        JobStatus.DRAFT,
    },
    JobStatus.IN_PROGRESS: {JobStatus.COMPLETED, JobStatus.ON_HOLD, JobStatus.CANCELLED},
    JobStatus.ON_HOLD: {JobStatus.SCHEDULED, JobStatus.IN_PROGRESS, JobStatus.CANCELLED},
    JobStatus.COMPLETED: {JobStatus.VERIFIED},
    JobStatus.VERIFIED: set(),
    JobStatus.CANCELLED: set(),
}

# Fields that stop being editable once the job reaches a given status.
LOCKED_FIELDS: dict[JobStatus, set[str]] = {
    JobStatus.IN_PROGRESS: {
        "parcel_id",
        "prescription_map_id",
        "product_id",
        "dose",
        "dose_unit",
        "target_area_ha",
    },
    JobStatus.COMPLETED: {
        "parcel_id",
        "prescription_map_id",
        "product_id",
        "dose",
        "dose_unit",
        "target_area_ha",
        "scheduled_start",
        "scheduled_end",
        "assigned_operator_id",
        "drone_id",
        "service_type",
    },
}

SPANISH_LABELS: dict[JobStatus, str] = {
    JobStatus.DRAFT: "Borrador",
    JobStatus.SCHEDULED: "Programado",
    JobStatus.IN_PROGRESS: "En ejecución",
    JobStatus.ON_HOLD: "En espera",
    JobStatus.COMPLETED: "Completado",
    JobStatus.VERIFIED: "Verificado",
    JobStatus.CANCELLED: "Cancelado",
}


def can_transition(current: JobStatus, target: JobStatus) -> bool:
    return target in TRANSITIONS.get(current, set())


def assert_transition(current: JobStatus, target: JobStatus) -> None:
    if not can_transition(current, target):
        allowed = sorted(s.value for s in TRANSITIONS.get(current, set()))
        raise ConflictError(
            f"No se puede pasar de '{SPANISH_LABELS[current]}' a '{SPANISH_LABELS[target]}'.",
            code="invalid_transition",
            details={"from": current.value, "to": target.value, "allowed": allowed},
        )


def allowed_transitions(current: JobStatus) -> list[str]:
    return sorted(s.value for s in TRANSITIONS.get(current, set()))


def assert_field_editable(status: JobStatus, field: str) -> None:
    if status == JobStatus.VERIFIED:
        raise ConflictError("Un trabajo verificado no admite modificaciones.", code="job_locked")
    locked = LOCKED_FIELDS.get(status, set())
    if field in locked:
        raise ConflictError(
            f"El campo '{field}' no se puede modificar con el trabajo en estado "
            f"'{SPANISH_LABELS[status]}'.",
            code="field_locked",
            details={"field": field, "status": status.value},
        )


def locked_fields_for(status: JobStatus) -> list[str]:
    if status == JobStatus.VERIFIED:
        return ["*"]
    return sorted(LOCKED_FIELDS.get(status, set()))
