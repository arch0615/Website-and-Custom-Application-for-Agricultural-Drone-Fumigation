"""Variable-rate prescription maps and their rate zones."""

from __future__ import annotations

import uuid
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import PrescriptionSourceFormat, PrescriptionStatus, RateUnit


class PrescriptionMap(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """A versioned prescription for one parcel.

    Uploading again for the same parcel creates version N+1; earlier versions
    are retained because completed jobs reference the version actually flown.
    """

    __tablename__ = "prescription_maps"
    __table_args__ = (
        UniqueConstraint("parcel_id", "version", name="uq_prescription_maps_parcel_version"),
        Index("ix_prescription_maps_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    source_format: Mapped[PrescriptionSourceFormat] = mapped_column(
        String(20), default=PrescriptionSourceFormat.MANUAL, nullable=False
    )
    source_file_key: Mapped[str | None] = mapped_column(String(500))
    source_filename: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[PrescriptionStatus] = mapped_column(
        String(20), default=PrescriptionStatus.DRAFT, nullable=False
    )
    parse_error: Mapped[str | None] = mapped_column(Text)
    field_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    # Derived statistics, recomputed whenever the zone set changes.
    rate_unit: Mapped[RateUnit] = mapped_column(String(10), default=RateUnit.L_HA, nullable=False)
    min_rate: Mapped[float | None] = mapped_column(Float)
    max_rate: Mapped[float | None] = mapped_column(Float)
    avg_rate: Mapped[float | None] = mapped_column(Float)
    total_volume: Mapped[float | None] = mapped_column(Float)
    zone_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    covered_area_ha: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    coverage_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    zones: Mapped[list[PrescriptionZone]] = relationship(
        back_populates="prescription_map",
        cascade="all, delete-orphan",
        order_by="PrescriptionZone.zone_index",
    )


class PrescriptionZone(UUIDMixin, Base):
    __tablename__ = "prescription_zones"
    __table_args__ = (
        Index("ix_prescription_zones_geometry", "geometry", postgresql_using="gist"),
        Index("ix_prescription_zones_map_index", "prescription_map_id", "zone_index"),
    )

    prescription_map_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("prescription_maps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    zone_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    label: Mapped[str | None] = mapped_column(String(120))
    geometry: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=False
    )
    rate: Mapped[float] = mapped_column(Float, nullable=False)
    area_ha: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL")
    )

    prescription_map: Mapped[PrescriptionMap] = relationship(back_populates="zones")
