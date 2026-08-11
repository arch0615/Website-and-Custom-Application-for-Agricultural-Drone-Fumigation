"""Parcel, zone, attachment and import schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AttachmentKind, ImportStatus, IrrigationType, ParcelStatus, ZoneKind
from app.schemas.common import GeoJSONGeometry, GeometryOut, PointOut, Schema, Timestamped


class ParcelZoneIn(Schema):
    kind: ZoneKind = ZoneKind.BUFFER
    name: str | None = Field(default=None, max_length=160)
    geometry: GeoJSONGeometry | None = None
    buffer_distance_m: float | None = Field(default=None, ge=0, le=1000)
    reason: str | None = Field(default=None, max_length=255)
    notes: str | None = None

    @model_validator(mode="after")
    def _needs_shape_or_distance(self) -> ParcelZoneIn:
        if self.geometry is None and self.buffer_distance_m is None:
            raise ValueError(
                "Indique una geometría o una distancia de retranqueo para generar la zona."
            )
        return self


class ParcelZoneOut(Schema):
    id: uuid.UUID
    kind: ZoneKind
    name: str | None = None
    geometry: GeometryOut = None
    area_ha: float
    buffer_distance_m: float | None = None
    reason: str | None = None
    notes: str | None = None


class ParcelBase(Schema):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=60)
    customer_id: uuid.UUID | None = None
    crop_type: str | None = Field(default=None, max_length=120)
    crop_variety: str | None = Field(default=None, max_length=120)
    planting_date: date | None = None
    expected_harvest_date: date | None = None
    irrigation_type: IrrigationType | None = None
    cadastral_ref: str | None = Field(default=None, max_length=120)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    owner_name: str | None = Field(default=None, max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=20)
    notes: str | None = None


class ParcelCreate(ParcelBase):
    geometry: GeoJSONGeometry
    zones: list[ParcelZoneIn] = Field(default_factory=list)


class ParcelUpdate(Schema):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=60)
    customer_id: uuid.UUID | None = None
    crop_type: str | None = Field(default=None, max_length=120)
    crop_variety: str | None = Field(default=None, max_length=120)
    planting_date: date | None = None
    expected_harvest_date: date | None = None
    irrigation_type: IrrigationType | None = None
    cadastral_ref: str | None = Field(default=None, max_length=120)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    owner_name: str | None = Field(default=None, max_length=200)
    tags: list[str] | None = None
    notes: str | None = None
    status: ParcelStatus | None = None


class ParcelGeometryUpdate(BaseModel):
    geometry: GeoJSONGeometry
    reason: str | None = Field(default=None, max_length=255)


class ParcelSummary(Schema):
    """The row shape used by list and map views — no full geometry payload."""

    id: uuid.UUID
    name: str
    code: str | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    area_ha: float
    crop_type: str | None = None
    municipality: str | None = None
    province: str | None = None
    status: ParcelStatus
    centroid: PointOut = None
    tags: list[str] = Field(default_factory=list)
    open_job_count: int = 0
    last_job_at: datetime | None = None
    created_at: datetime


class ParcelOut(ParcelBase, Timestamped):
    id: uuid.UUID
    organization_id: uuid.UUID
    geometry: GeometryOut = None
    centroid: PointOut = None
    bbox: list[float] | None = None
    area_ha: float
    sprayable_area_ha: float | None = None
    perimeter_m: float | None = None
    geometry_version: int
    status: ParcelStatus
    customer_name: str | None = None
    zones: list[ParcelZoneOut] = Field(default_factory=list)
    attachment_count: int = 0
    prescription_count: int = 0
    job_count: int = 0


class ParcelAttachmentIn(BaseModel):
    file_key: str = Field(max_length=500)
    filename: str = Field(max_length=255)
    content_type: str | None = None
    size_bytes: int | None = None
    kind: AttachmentKind = AttachmentKind.OTHER
    caption: str | None = Field(default=None, max_length=500)


class ParcelAttachmentOut(Schema):
    id: uuid.UUID
    kind: AttachmentKind
    filename: str
    content_type: str | None = None
    size_bytes: int | None = None
    caption: str | None = None
    download_url: str | None = None
    created_at: datetime


class ParcelImportPreviewRequest(BaseModel):
    file_key: str = Field(max_length=500)
    filename: str = Field(max_length=255)


class ImportFeaturePreview(BaseModel):
    index: int
    name: str | None = None
    area_ha: float
    properties: dict[str, Any]
    geometry: dict[str, Any]
    valid: bool
    error: str | None = None
    overlaps_existing: bool = False


class ParcelImportPreviewResponse(BaseModel):
    total: int
    valid_count: int
    invalid_count: int
    available_fields: list[str]
    suggested_mapping: dict[str, str]
    features: list[ImportFeaturePreview]


class ParcelImportCommitRequest(BaseModel):
    file_key: str = Field(max_length=500)
    filename: str = Field(max_length=255)
    field_mapping: dict[str, str] = Field(default_factory=dict)
    accepted_indexes: list[int] | None = None
    customer_id: uuid.UUID | None = None
    default_crop_type: str | None = None
    skip_overlapping: bool = True


class ImportJobOut(Schema):
    id: uuid.UUID
    entity: str
    filename: str
    status: ImportStatus
    total_features: int
    created_count: int
    skipped_count: int
    failed_count: int
    report: dict[str, Any]
    error: str | None = None
    created_at: datetime


class ParcelBulkRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    action: str = Field(pattern="^(delete|restore|archive|activate|set_crop|set_customer|add_tag)$")
    crop_type: str | None = None
    customer_id: uuid.UUID | None = None
    tag: str | None = None
