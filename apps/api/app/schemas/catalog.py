"""Product and drone catalog schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field, model_validator

from app.models.enums import DoseUnit, DroneStatus, HazardClass
from app.schemas.common import Schema, Timestamped


class ProductBase(Schema):
    commercial_name: str = Field(min_length=1, max_length=200)
    active_ingredient: str | None = Field(default=None, max_length=300)
    registration_number: str | None = Field(default=None, max_length=60)
    manufacturer: str | None = Field(default=None, max_length=200)
    authorized_crops: list[str] = Field(default_factory=list, max_length=100)
    target_pests: list[str] = Field(default_factory=list, max_length=100)
    min_dose: float | None = Field(default=None, ge=0)
    max_dose: float | None = Field(default=None, ge=0)
    dose_unit: DoseUnit = DoseUnit.L_HA
    pre_harvest_interval_days: int | None = Field(default=None, ge=0, le=365)
    reentry_interval_hours: int | None = Field(default=None, ge=0, le=720)
    buffer_distance_m: float | None = Field(default=None, ge=0, le=500)
    hazard_class: HazardClass = HazardClass.NONE
    aerial_application_allowed: bool = True
    sds_file_key: str | None = Field(default=None, max_length=500)
    notes: str | None = None

    @model_validator(mode="after")
    def _dose_range_ordered(self) -> ProductBase:
        if (
            self.min_dose is not None
            and self.max_dose is not None
            and self.min_dose > self.max_dose
        ):
            raise ValueError("La dosis mínima no puede superar a la máxima.")
        return self


class ProductCreate(ProductBase):
    pass


class ProductUpdate(Schema):
    commercial_name: str | None = Field(default=None, min_length=1, max_length=200)
    active_ingredient: str | None = Field(default=None, max_length=300)
    registration_number: str | None = Field(default=None, max_length=60)
    manufacturer: str | None = Field(default=None, max_length=200)
    authorized_crops: list[str] | None = None
    target_pests: list[str] | None = None
    min_dose: float | None = Field(default=None, ge=0)
    max_dose: float | None = Field(default=None, ge=0)
    dose_unit: DoseUnit | None = None
    pre_harvest_interval_days: int | None = Field(default=None, ge=0, le=365)
    reentry_interval_hours: int | None = Field(default=None, ge=0, le=720)
    buffer_distance_m: float | None = Field(default=None, ge=0, le=500)
    hazard_class: HazardClass | None = None
    aerial_application_allowed: bool | None = None
    sds_file_key: str | None = Field(default=None, max_length=500)
    notes: str | None = None
    is_active: bool | None = None


class ProductOut(ProductBase, Timestamped):
    id: uuid.UUID
    organization_id: uuid.UUID
    is_active: bool
    sds_download_url: str | None = None
    usage_count: int = 0


class DroneBase(Schema):
    name: str = Field(min_length=1, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str = Field(min_length=1, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    registration_number: str | None = Field(default=None, max_length=120)
    tank_capacity_l: float | None = Field(default=None, ge=0, le=1000)
    spray_width_m: float | None = Field(default=None, ge=0, le=100)
    max_flight_minutes: int | None = Field(default=None, ge=0, le=600)
    flow_rate_l_min: float | None = Field(default=None, ge=0, le=100)
    maintenance_due_at: date | None = None
    last_maintenance_at: date | None = None
    insurance_expiry: date | None = None
    notes: str | None = None


class DroneCreate(DroneBase):
    pass


class DroneUpdate(Schema):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, min_length=1, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    registration_number: str | None = Field(default=None, max_length=120)
    tank_capacity_l: float | None = Field(default=None, ge=0, le=1000)
    spray_width_m: float | None = Field(default=None, ge=0, le=100)
    max_flight_minutes: int | None = Field(default=None, ge=0, le=600)
    flow_rate_l_min: float | None = Field(default=None, ge=0, le=100)
    status: DroneStatus | None = None
    maintenance_due_at: date | None = None
    last_maintenance_at: date | None = None
    insurance_expiry: date | None = None
    notes: str | None = None


class DroneOut(DroneBase, Timestamped):
    id: uuid.UUID
    organization_id: uuid.UUID
    status: DroneStatus
    total_flight_hours: float
    is_available: bool
    maintenance_overdue: bool = False
    insurance_expired: bool = False


class MaintenanceWindowIn(Schema):
    starts_at: datetime
    ends_at: datetime
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _ordered(self) -> MaintenanceWindowIn:
        if self.ends_at <= self.starts_at:
            raise ValueError("La fecha de fin debe ser posterior a la de inicio.")
        return self


class MaintenanceWindowOut(MaintenanceWindowIn):
    id: uuid.UUID
    drone_id: uuid.UUID
