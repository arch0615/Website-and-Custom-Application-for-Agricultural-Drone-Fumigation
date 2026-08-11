"""Prescription map schemas: upload, parse preview, zones, statistics."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import PrescriptionSourceFormat, PrescriptionStatus, RateUnit
from app.schemas.common import GeoJSONGeometry, GeometryOut, Schema, Timestamped


class PrescriptionZoneIn(BaseModel):
    geometry: GeoJSONGeometry
    rate: float = Field(ge=0, le=2000)
    label: str | None = Field(default=None, max_length=120)
    product_id: uuid.UUID | None = None


class PrescriptionZoneOut(Schema):
    id: uuid.UUID
    zone_index: int
    label: str | None = None
    geometry: GeometryOut = None
    rate: float
    area_ha: float
    volume: float
    product_id: uuid.UUID | None = None


class PrescriptionUploadRequest(BaseModel):
    """Ingest a file that has already been uploaded to object storage."""

    file_key: str = Field(max_length=500)
    filename: str = Field(max_length=255)
    name: str | None = Field(default=None, max_length=200)
    rate_field: str | None = None
    rate_unit: RateUnit | None = None
    clip_to_parcel: bool = True


class PrescriptionManualCreate(BaseModel):
    """Author a prescription in-app, with no file at all."""

    name: str = Field(min_length=1, max_length=200)
    rate_unit: RateUnit = RateUnit.L_HA
    uniform_rate: float | None = Field(default=None, ge=0, le=2000)
    zones: list[PrescriptionZoneIn] = Field(default_factory=list)
    notes: str | None = None

    @model_validator(mode="after")
    def _one_of(self) -> PrescriptionManualCreate:
        if self.uniform_rate is None and not self.zones:
            raise ValueError("Indique una dosis uniforme o al menos una zona.")
        if self.uniform_rate is not None and self.zones:
            raise ValueError("Use una dosis uniforme o zonas, no ambas.")
        return self


class PrescriptionUpdate(Schema):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    rate_unit: RateUnit | None = None
    notes: str | None = None
    is_active: bool | None = None


class PrescriptionZoneRateUpdate(BaseModel):
    zone_id: uuid.UUID
    rate: float = Field(ge=0, le=2000)


class PrescriptionSummary(Schema):
    id: uuid.UUID
    parcel_id: uuid.UUID
    parcel_name: str | None = None
    name: str
    version: int
    status: PrescriptionStatus
    source_format: PrescriptionSourceFormat
    rate_unit: RateUnit
    min_rate: float | None = None
    max_rate: float | None = None
    avg_rate: float | None = None
    total_volume: float | None = None
    zone_count: int
    covered_area_ha: float
    coverage_pct: float
    is_active: bool
    created_at: datetime


class PrescriptionOut(PrescriptionSummary, Timestamped):
    organization_id: uuid.UUID
    source_filename: str | None = None
    parse_error: str | None = None
    field_mapping: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    zones: list[PrescriptionZoneOut] = Field(default_factory=list)
    histogram: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    job_count: int = 0


class PrescriptionPreviewResponse(BaseModel):
    """What the parser found, before the user commits the map."""

    detected_format: PrescriptionSourceFormat
    rate_field: str | None = None
    rate_unit: RateUnit
    available_fields: list[str]
    zone_count: int
    covered_area_ha: float
    coverage_pct: float
    min_rate: float | None = None
    max_rate: float | None = None
    avg_rate: float | None = None
    total_volume: float | None = None
    warnings: list[str] = Field(default_factory=list)
    zones: list[dict[str, Any]] = Field(default_factory=list)


class PrescriptionCompareResponse(BaseModel):
    left: PrescriptionSummary
    right: PrescriptionSummary
    delta_total_volume: float | None = None
    delta_avg_rate: float | None = None
    delta_covered_area_ha: float | None = None
