"""Treatment register schemas. Note the deliberate absence of a delete shape."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import DoseUnit
from app.schemas.common import Schema


class TreatmentRecordSummary(Schema):
    id: uuid.UUID
    job_id: uuid.UUID
    job_code: str
    parcel_id: uuid.UUID
    parcel_name: str
    customer_name: str | None = None
    crop: str | None = None
    treated_area_ha: float
    product_name: str
    registration_number: str | None = None
    dose: float | None = None
    dose_unit: DoseUnit
    operator_name: str | None = None
    start_at: datetime
    end_at: datetime | None = None
    is_signed: bool = False
    signed_at: datetime | None = None
    is_current: bool = True


class TreatmentRecordOut(TreatmentRecordSummary):
    organization_id: uuid.UUID
    parcel_cadastral_ref: str | None = None
    parcel_municipality: str | None = None
    parcel_province: str | None = None
    parcel_geometry: dict[str, Any] | None = None
    crop_variety: str | None = None
    active_ingredient: str | None = None
    total_quantity_applied: float | None = None
    target_pest: str | None = None
    application_method: str
    operator_licence_number: str | None = None
    operator_licence_expiry: datetime | None = None
    drone_model: str | None = None
    drone_registration: str | None = None
    wind_speed_ms: float | None = None
    wind_direction_deg: float | None = None
    wind_direction_label: str | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    buffer_distances_applied: dict[str, Any] = Field(default_factory=dict)
    pre_harvest_interval_days: int | None = None
    reentry_interval_hours: int | None = None
    reentry_datetime: datetime | None = None
    harvest_allowed_from: datetime | None = None
    notes: str | None = None
    signed_by_name: str | None = None
    record_hash: str | None = None
    integrity_valid: bool = True
    amended_from_id: uuid.UUID | None = None
    amendment_reason: str | None = None
    superseded_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TreatmentRecordUpdate(BaseModel):
    """Only permitted before signing. After signing, use /amend."""

    target_pest: str | None = Field(default=None, max_length=200)
    treated_area_ha: float | None = Field(default=None, ge=0)
    total_quantity_applied: float | None = Field(default=None, ge=0)
    wind_speed_ms: float | None = Field(default=None, ge=0, le=60)
    wind_direction_deg: float | None = Field(default=None, ge=0, le=360)
    temperature_c: float | None = Field(default=None, ge=-40, le=60)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    notes: str | None = None


class TreatmentRecordAmend(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)
    changes: dict[str, Any] = Field(default_factory=dict)


class RegisterExportRequest(BaseModel):
    date_from: datetime | None = None
    date_to: datetime | None = None
    parcel_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    format: str = Field(default="csv", pattern="^(csv|geojson|html)$")


class ComplianceAlert(BaseModel):
    kind: str
    severity: str
    message: str
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    link: str | None = None
