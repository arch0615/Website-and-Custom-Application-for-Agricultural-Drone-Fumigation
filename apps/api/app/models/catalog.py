"""Operational catalogs: plant protection products and the drone fleet."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import DoseUnit, DroneStatus, HazardClass


class Product(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """A registered plant protection product.

    ``registration_number``, dose range and intervals are not decoration: they
    are validated on job creation and copied verbatim into the legal register.
    """

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "registration_number", name="uq_products_org_registration"
        ),
        Index("ix_products_org_name", "organization_id", "commercial_name"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    commercial_name: Mapped[str] = mapped_column(String(200), nullable=False)
    active_ingredient: Mapped[str | None] = mapped_column(String(300))
    registration_number: Mapped[str | None] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(200))

    authorized_crops: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    target_pests: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)

    min_dose: Mapped[float | None] = mapped_column(Float)
    max_dose: Mapped[float | None] = mapped_column(Float)
    dose_unit: Mapped[DoseUnit] = mapped_column(String(10), default=DoseUnit.L_HA, nullable=False)

    pre_harvest_interval_days: Mapped[int | None] = mapped_column(Integer)
    reentry_interval_hours: Mapped[int | None] = mapped_column(Integer)
    buffer_distance_m: Mapped[float | None] = mapped_column(Float)
    hazard_class: Mapped[HazardClass] = mapped_column(String(10), default=HazardClass.NONE)
    aerial_application_allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    sds_file_key: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    def allows_crop(self, crop: str | None) -> bool:
        if not self.authorized_crops:
            return True
        if not crop:
            return False
        target = crop.strip().lower()
        return any(target == c.strip().lower() for c in self.authorized_crops)

    def dose_in_range(self, dose: float) -> bool:
        if self.min_dose is not None and dose < self.min_dose:
            return False
        return not (self.max_dose is not None and dose > self.max_dose)


class Drone(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "drones"
    __table_args__ = (
        UniqueConstraint("organization_id", "serial_number", name="uq_drones_org_serial"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(120))
    registration_number: Mapped[str | None] = mapped_column(String(120))

    tank_capacity_l: Mapped[float | None] = mapped_column(Float)
    spray_width_m: Mapped[float | None] = mapped_column(Float)
    max_flight_minutes: Mapped[int | None] = mapped_column(Integer)
    flow_rate_l_min: Mapped[float | None] = mapped_column(Float)

    status: Mapped[DroneStatus] = mapped_column(
        String(20), default=DroneStatus.AVAILABLE, nullable=False
    )
    maintenance_due_at: Mapped[date | None] = mapped_column(Date)
    last_maintenance_at: Mapped[date | None] = mapped_column(Date)
    insurance_expiry: Mapped[date | None] = mapped_column(Date)
    total_flight_hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    @property
    def is_available(self) -> bool:
        return self.status == DroneStatus.AVAILABLE and self.deleted_at is None


class MaintenanceWindow(UUIDMixin, TimestampMixin, Base):
    """Blackout periods used by the scheduling conflict checks."""

    __tablename__ = "maintenance_windows"

    drone_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("drones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255))
