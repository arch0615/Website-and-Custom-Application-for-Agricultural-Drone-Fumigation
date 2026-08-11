"""Job lifecycle schemas: planning, scheduling, field execution, incidents."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    AttachmentKind,
    CancelReason,
    DoseUnit,
    IncidentKind,
    IncidentSeverity,
    JobPriority,
    JobStatus,
    ServiceType,
)
from app.schemas.common import Schema, Timestamped


class JobBase(Schema):
    parcel_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    prescription_map_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    service_type: ServiceType = ServiceType.OTHER
    priority: JobPriority = JobPriority.NORMAL
    dose: float | None = Field(default=None, ge=0, le=2000)
    dose_unit: DoseUnit = DoseUnit.L_HA
    target_pest: str | None = Field(default=None, max_length=200)
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _schedule_ordered(self) -> JobBase:
        if (
            self.scheduled_start
            and self.scheduled_end
            and self.scheduled_end <= self.scheduled_start
        ):
            raise ValueError("La hora de fin debe ser posterior a la de inicio.")
        return self


class JobCreate(JobBase):
    status: JobStatus = JobStatus.DRAFT

    @model_validator(mode="after")
    def _only_initial_states(self) -> JobCreate:
        if self.status not in (JobStatus.DRAFT, JobStatus.SCHEDULED):
            raise ValueError("Un trabajo solo puede crearse en estado borrador o programado.")
        if self.status == JobStatus.SCHEDULED and not self.scheduled_start:
            raise ValueError("Un trabajo programado necesita fecha de inicio.")
        return self


class JobBulkCreate(BaseModel):
    parcel_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    service_type: ServiceType = ServiceType.OTHER
    product_id: uuid.UUID | None = None
    dose: float | None = Field(default=None, ge=0)
    dose_unit: DoseUnit = DoseUnit.L_HA
    scheduled_start: datetime | None = None
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None
    priority: JobPriority = JobPriority.NORMAL
    use_active_prescription: bool = True


class JobRecurringCreate(BaseModel):
    parcel_id: uuid.UUID
    service_type: ServiceType = ServiceType.OTHER
    product_id: uuid.UUID | None = None
    dose: float | None = None
    first_start: datetime
    repeat_every_days: int = Field(ge=1, le=365)
    until: date
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None


class JobUpdate(Schema):
    customer_id: uuid.UUID | None = None
    prescription_map_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    service_type: ServiceType | None = None
    priority: JobPriority | None = None
    dose: float | None = Field(default=None, ge=0, le=2000)
    dose_unit: DoseUnit | None = None
    target_pest: str | None = Field(default=None, max_length=200)
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None
    sequence_order: int | None = None
    notes: str | None = None


class JobStatusChange(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class JobScheduleRequest(BaseModel):
    scheduled_start: datetime
    scheduled_end: datetime | None = None
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None
    force: bool = Field(default=False, description="Ignore scheduling conflicts")


class WeatherIn(BaseModel):
    wind_speed_ms: float | None = Field(default=None, ge=0, le=60)
    wind_direction_deg: float | None = Field(default=None, ge=0, le=360)
    temperature_c: float | None = Field(default=None, ge=-40, le=60)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    source: str | None = None


class JobStartRequest(BaseModel):
    """The operator's pre-flight confirmation, captured in the field."""

    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    weather: WeatherIn | None = None
    checklist_licence_valid: bool = False
    checklist_product_correct: bool = False
    checklist_tank_loaded: bool = False
    checklist_weather_acceptable: bool = False
    wind_override_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _all_checked(self) -> JobStartRequest:
        missing = [
            label
            for flag, label in [
                (self.checklist_licence_valid, "licencia en vigor"),
                (self.checklist_product_correct, "producto correcto"),
                (self.checklist_tank_loaded, "depósito cargado"),
                (self.checklist_weather_acceptable, "condiciones meteorológicas aceptables"),
            ]
            if not flag
        ]
        if missing:
            raise ValueError("Confirme la lista de comprobación: " + ", ".join(missing) + ".")
        return self


class JobCompleteRequest(BaseModel):
    actual_area_ha: float = Field(ge=0)
    actual_volume_l: float | None = Field(default=None, ge=0)
    tank_refills: int | None = Field(default=None, ge=0, le=100)
    deviation_reason: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)
    weather: WeatherIn | None = None
    create_followup_for_remainder: bool = False


class JobCancelRequest(BaseModel):
    reason: CancelReason
    note: str | None = Field(default=None, max_length=1000)


class JobHoldRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class JobClientRequest(BaseModel):
    """A farmer asking for work from their own area — always lands as DRAFT."""

    parcel_id: uuid.UUID
    service_type: ServiceType = ServiceType.OTHER
    preferred_start: date | None = None
    preferred_end: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class JobEventOut(Schema):
    id: uuid.UUID
    action: str
    from_status: JobStatus | None = None
    to_status: JobStatus | None = None
    reason: str | None = None
    actor_name: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class JobAttachmentIn(BaseModel):
    file_key: str = Field(max_length=500)
    filename: str = Field(max_length=255)
    content_type: str | None = None
    size_bytes: int | None = None
    kind: AttachmentKind = AttachmentKind.DURING
    caption: str | None = Field(default=None, max_length=500)
    latitude: float | None = None
    longitude: float | None = None


class JobAttachmentOut(Schema):
    id: uuid.UUID
    kind: AttachmentKind
    filename: str
    content_type: str | None = None
    size_bytes: int | None = None
    caption: str | None = None
    download_url: str | None = None
    created_at: datetime


class JobSummary(Schema):
    id: uuid.UUID
    code: str
    status: JobStatus
    priority: JobPriority
    service_type: ServiceType
    parcel_id: uuid.UUID
    parcel_name: str | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    product_name: str | None = None
    operator_name: str | None = None
    drone_name: str | None = None
    target_area_ha: float
    dose: float | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    progress_pct: float = 0.0
    is_overdue: bool = False
    created_at: datetime


class JobOut(JobSummary, Timestamped):
    organization_id: uuid.UUID
    prescription_map_id: uuid.UUID | None = None
    prescription_name: str | None = None
    product_id: uuid.UUID | None = None
    assigned_operator_id: uuid.UUID | None = None
    drone_id: uuid.UUID | None = None
    dose_unit: DoseUnit
    total_volume_planned_l: float | None = None
    target_pest: str | None = None
    actual_area_ha: float | None = None
    actual_volume_l: float | None = None
    tank_refills: int | None = None
    deviation_reason: str | None = None
    wind_speed_ms: float | None = None
    wind_direction_deg: float | None = None
    wind_direction_label: str | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    wind_override_reason: str | None = None
    cancel_reason: CancelReason | None = None
    cancel_note: str | None = None
    hold_reason: str | None = None
    notes: str | None = None
    is_client_request: bool
    verified_at: datetime | None = None
    parcel_geometry: dict[str, Any] | None = None
    allowed_transitions: list[str] = Field(default_factory=list)
    locked_fields: list[str] = Field(default_factory=list)
    events: list[JobEventOut] = Field(default_factory=list)
    attachments: list[JobAttachmentOut] = Field(default_factory=list)
    has_treatment_record: bool = False
    treatment_record_id: uuid.UUID | None = None


class PreflightResponse(BaseModel):
    passed: bool
    blockers: list[dict[str, str]] = Field(default_factory=list)
    warnings: list[dict[str, str]] = Field(default_factory=list)
    weather: dict[str, Any] | None = None
    wind_limit_ms: float


class ScheduleConflict(BaseModel):
    kind: str
    job_id: uuid.UUID | None = None
    job_code: str | None = None
    message: str


class IncidentIn(Schema):
    job_id: uuid.UUID | None = None
    kind: IncidentKind
    severity: IncidentSeverity = IncidentSeverity.LOW
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3)
    occurred_at: datetime | None = None


class IncidentUpdate(Schema):
    severity: IncidentSeverity | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    resolution: str | None = None
    resolved: bool | None = None


class IncidentOut(Timestamped):
    id: uuid.UUID
    job_id: uuid.UUID | None = None
    job_code: str | None = None
    kind: IncidentKind
    severity: IncidentSeverity
    title: str
    description: str
    resolution: str | None = None
    occurred_at: datetime
    resolved_at: datetime | None = None
    reported_by_name: str | None = None
