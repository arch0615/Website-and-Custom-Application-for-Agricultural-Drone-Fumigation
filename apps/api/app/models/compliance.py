"""The treatment register — the legally required record of each application.

Design constraints that differ from every other table here:
  * created automatically on job completion, never by hand;
  * no delete endpoint exists;
  * once signed the row is immutable — corrections create a linked amendment;
  * ``record_hash`` covers the canonical serialization so tampering is evident.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDMixin
from app.models.enums import DoseUnit


class TreatmentRecord(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "treatment_records"
    __table_args__ = (
        # One *current* record per job. Amendments reuse the same job_id, so the
        # uniqueness must exclude superseded rows or corrections become impossible.
        Index(
            "uq_treatment_records_current_job",
            "job_id",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
        ),
        Index("ix_treatment_records_org_start", "organization_id", "start_at"),
        Index("ix_treatment_records_parcel", "parcel_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False
    )
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )

    # --- Denormalized on purpose: the record must survive edits to its sources
    job_code: Mapped[str] = mapped_column(String(30), nullable=False)
    parcel_name: Mapped[str] = mapped_column(String(200), nullable=False)
    parcel_cadastral_ref: Mapped[str | None] = mapped_column(String(120))
    parcel_municipality: Mapped[str | None] = mapped_column(String(120))
    parcel_province: Mapped[str | None] = mapped_column(String(120))
    parcel_geometry_snapshot: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False)
    )
    customer_name: Mapped[str | None] = mapped_column(String(200))

    crop: Mapped[str | None] = mapped_column(String(120))
    crop_variety: Mapped[str | None] = mapped_column(String(120))
    treated_area_ha: Mapped[float] = mapped_column(Float, nullable=False)

    # --- Product
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(60))
    active_ingredient: Mapped[str | None] = mapped_column(String(300))
    dose: Mapped[float | None] = mapped_column(Float)
    dose_unit: Mapped[DoseUnit] = mapped_column(String(10), default=DoseUnit.L_HA)
    total_quantity_applied: Mapped[float | None] = mapped_column(Float)
    target_pest: Mapped[str | None] = mapped_column(String(200))
    application_method: Mapped[str] = mapped_column(String(60), default="AERIAL_UAS")

    # --- Who and with what
    operator_name: Mapped[str | None] = mapped_column(String(200))
    operator_licence_number: Mapped[str | None] = mapped_column(String(100))
    operator_licence_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    drone_model: Mapped[str | None] = mapped_column(String(120))
    drone_registration: Mapped[str | None] = mapped_column(String(120))

    # --- When and under what conditions
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    wind_speed_ms: Mapped[float | None] = mapped_column(Float)
    wind_direction_deg: Mapped[float | None] = mapped_column(Float)
    temperature_c: Mapped[float | None] = mapped_column(Float)
    humidity_pct: Mapped[float | None] = mapped_column(Float)

    # --- Safety intervals and setbacks
    buffer_distances_applied: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    pre_harvest_interval_days: Mapped[int | None] = mapped_column(Integer)
    reentry_interval_hours: Mapped[int | None] = mapped_column(Integer)
    reentry_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    harvest_allowed_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    notes: Mapped[str | None] = mapped_column(Text)

    # --- Integrity
    signed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    signed_by_name: Mapped[str | None] = mapped_column(String(200))
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    record_hash: Mapped[str | None] = mapped_column(String(64))

    # --- Amendments (corrections never overwrite)
    amended_from_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("treatment_records.id", ondelete="SET NULL")
    )
    amendment_reason: Mapped[str | None] = mapped_column(Text)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_signed(self) -> bool:
        return self.signed_at is not None

    @property
    def is_current(self) -> bool:
        return self.superseded_at is None
