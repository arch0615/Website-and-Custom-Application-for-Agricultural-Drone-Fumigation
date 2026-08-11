"""Parcels: the geospatial foundation. A parcel is a polygon, not a text field."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geometry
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import (
    AttachmentKind,
    ImportStatus,
    IrrigationType,
    ParcelStatus,
    ZoneKind,
)


class Parcel(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "parcels"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_parcels_org_code"),
        Index("ix_parcels_org_customer", "organization_id", "customer_id"),
        Index("ix_parcels_geometry", "geometry", postgresql_using="gist"),
        Index("ix_parcels_centroid", "centroid", postgresql_using="gist"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str | None] = mapped_column(String(60))

    # Stored in WGS84; area is computed on the geography type so it is in m².
    geometry: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=False
    )
    centroid: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    area_ha: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    geometry_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    crop_type: Mapped[str | None] = mapped_column(String(120), index=True)
    crop_variety: Mapped[str | None] = mapped_column(String(120))
    planting_date: Mapped[date | None] = mapped_column(Date)
    expected_harvest_date: Mapped[date | None] = mapped_column(Date)
    irrigation_type: Mapped[IrrigationType | None] = mapped_column(String(20))

    cadastral_ref: Mapped[str | None] = mapped_column(String(120), index=True)
    municipality: Mapped[str | None] = mapped_column(String(120), index=True)
    province: Mapped[str | None] = mapped_column(String(120))
    owner_name: Mapped[str | None] = mapped_column(String(200))

    tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ParcelStatus] = mapped_column(
        String(20), default=ParcelStatus.ACTIVE, nullable=False
    )

    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    zones: Mapped[list[ParcelZone]] = relationship(
        back_populates="parcel", cascade="all, delete-orphan"
    )
    attachments: Mapped[list[ParcelAttachment]] = relationship(
        back_populates="parcel", cascade="all, delete-orphan"
    )
    geometry_history: Mapped[list[ParcelGeometryHistory]] = relationship(
        back_populates="parcel", cascade="all, delete-orphan"
    )


class ParcelZone(UUIDMixin, TimestampMixin, Base):
    """Sub-polygons: regulatory buffers, no-spray exclusions, agronomic zones.

    Buffer and exclusion zones are subtracted from the sprayable area, which is
    what the treatment register reports as treated hectares.
    """

    __tablename__ = "parcel_zones"
    __table_args__ = (Index("ix_parcel_zones_geometry", "geometry", postgresql_using="gist"),)

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[ZoneKind] = mapped_column(String(20), nullable=False, default=ZoneKind.BUFFER)
    name: Mapped[str | None] = mapped_column(String(160))
    geometry: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=False
    )
    area_ha: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    buffer_distance_m: Mapped[float | None] = mapped_column(Float)
    reason: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)

    parcel: Mapped[Parcel] = relationship(back_populates="zones")


class ParcelGeometryHistory(UUIDMixin, Base):
    """Previous boundaries, kept so historical jobs still reference the shape
    that was actually treated. Required for a defensible treatment register."""

    __tablename__ = "parcel_geometry_history"

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False), nullable=False
    )
    area_ha: Mapped[float] = mapped_column(Float, nullable=False)
    replaced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))

    parcel: Mapped[Parcel] = relationship(back_populates="geometry_history")


class ParcelAttachment(UUIDMixin, Base):
    __tablename__ = "parcel_attachments"

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[AttachmentKind] = mapped_column(String(20), default=AttachmentKind.OTHER)
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    caption: Mapped[str | None] = mapped_column(String(500))
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    parcel: Mapped[Parcel] = relationship(back_populates="attachments")


class ImportJob(UUIDMixin, TimestampMixin, Base):
    """Tracks an async bulk import (parcels or prescription maps)."""

    __tablename__ = "import_jobs"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity: Mapped[str] = mapped_column(String(40), nullable=False, default="parcel")
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[ImportStatus] = mapped_column(String(20), default=ImportStatus.PENDING)
    total_features: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    field_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
