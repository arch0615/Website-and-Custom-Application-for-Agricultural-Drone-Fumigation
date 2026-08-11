"""Spray jobs, their audit trail, and the reserved telemetry tables.

``flights`` and ``track_points`` are deliberately created empty in the MVP.
They exist so that real-time monitoring — an explicit roadmap item — can be
added without a schema migration against live operational data.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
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


class Job(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_jobs_org_code"),
        Index("ix_jobs_org_status", "organization_id", "status"),
        Index("ix_jobs_org_scheduled", "organization_id", "scheduled_start"),
        Index("ix_jobs_operator_scheduled", "assigned_operator_id", "scheduled_start"),
        Index("ix_jobs_org_customer", "organization_id", "customer_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False, index=True)

    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
    )
    prescription_map_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("prescription_maps.id", ondelete="RESTRICT")
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT")
    )
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL")
    )

    # The boundary as it stood when the job was created. Frozen evidence.
    parcel_geometry_snapshot: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=False)
    )
    parcel_name_snapshot: Mapped[str | None] = mapped_column(String(200))

    service_type: Mapped[ServiceType] = mapped_column(
        String(20), default=ServiceType.OTHER, nullable=False
    )
    status: Mapped[JobStatus] = mapped_column(String(20), default=JobStatus.DRAFT, nullable=False)
    priority: Mapped[JobPriority] = mapped_column(String(10), default=JobPriority.NORMAL)

    # Plan
    dose: Mapped[float | None] = mapped_column(Float)
    dose_unit: Mapped[DoseUnit] = mapped_column(String(10), default=DoseUnit.L_HA)
    target_area_ha: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_volume_planned_l: Mapped[float | None] = mapped_column(Float)
    target_pest: Mapped[str | None] = mapped_column(String(200))

    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    drone_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("drones.id", ondelete="SET NULL"), index=True
    )
    sequence_order: Mapped[int | None] = mapped_column(Integer)

    # Execution
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actual_area_ha: Mapped[float | None] = mapped_column(Float)
    actual_volume_l: Mapped[float | None] = mapped_column(Float)
    tank_refills: Mapped[int | None] = mapped_column(Integer)
    deviation_reason: Mapped[str | None] = mapped_column(Text)
    start_latitude: Mapped[float | None] = mapped_column(Float)
    start_longitude: Mapped[float | None] = mapped_column(Float)

    # Weather captured at start — safety control and legal evidence.
    wind_speed_ms: Mapped[float | None] = mapped_column(Float)
    wind_direction_deg: Mapped[float | None] = mapped_column(Float)
    temperature_c: Mapped[float | None] = mapped_column(Float)
    humidity_pct: Mapped[float | None] = mapped_column(Float)
    weather_source: Mapped[str | None] = mapped_column(String(60))
    wind_override_reason: Mapped[str | None] = mapped_column(Text)

    cancel_reason: Mapped[CancelReason | None] = mapped_column(String(30))
    cancel_note: Mapped[str | None] = mapped_column(Text)
    hold_reason: Mapped[str | None] = mapped_column(Text)
    status_before_hold: Mapped[JobStatus | None] = mapped_column(String(20))

    notes: Mapped[str | None] = mapped_column(Text)
    is_client_request: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    parent_job_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL")
    )

    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    events: Mapped[list[JobEvent]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="JobEvent.created_at"
    )
    attachments: Mapped[list[JobAttachment]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    flights: Mapped[list[Flight]] = relationship(back_populates="job", cascade="all, delete-orphan")

    @property
    def progress_pct(self) -> float:
        if not self.target_area_ha:
            return 0.0
        if self.status in (JobStatus.COMPLETED, JobStatus.VERIFIED):
            done = self.actual_area_ha or self.target_area_ha
        elif self.status == JobStatus.IN_PROGRESS:
            done = self.actual_area_ha or 0.0
        else:
            return 0.0
        return round(min(done / self.target_area_ha, 1.0) * 100, 1)


class JobEvent(UUIDMixin, Base):
    """Append-only status trail. Never updated, never deleted."""

    __tablename__ = "job_events"
    __table_args__ = (Index("ix_job_events_job_created", "job_id", "created_at"),)

    job_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[JobStatus | None] = mapped_column(String(20))
    to_status: Mapped[JobStatus | None] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_name: Mapped[str | None] = mapped_column(String(200))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    job: Mapped[Job] = relationship(back_populates="events")


class JobAttachment(UUIDMixin, Base):
    __tablename__ = "job_attachments"

    job_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[AttachmentKind] = mapped_column(String(20), default=AttachmentKind.OTHER)
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    caption: Mapped[str | None] = mapped_column(String(500))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    job: Mapped[Job] = relationship(back_populates="attachments")


class Incident(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "incidents"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[IncidentKind] = mapped_column(String(30), nullable=False)
    severity: Mapped[IncidentSeverity] = mapped_column(
        String(20), default=IncidentSeverity.LOW, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reported_by_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


# ---------------------------------------------------------------------------
# Reserved for the real-time monitoring roadmap. Created empty in the MVP.
# ---------------------------------------------------------------------------
class Flight(UUIDMixin, Base):
    __tablename__ = "flights"

    job_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    drone_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("drones.id", ondelete="SET NULL")
    )
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    area_covered_ha: Mapped[float | None] = mapped_column(Float)
    volume_applied_l: Mapped[float | None] = mapped_column(Float)
    battery_cycles: Mapped[int | None] = mapped_column(Integer)
    track_geometry: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=4326, spatial_index=False)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    job: Mapped[Job] = relationship(back_populates="flights")


class TrackPoint(UUIDMixin, Base):
    __tablename__ = "track_points"
    __table_args__ = (
        Index("ix_track_points_flight_ts", "flight_id", "ts"),
        Index("ix_track_points_geom", "geom", postgresql_using="gist"),
    )

    flight_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("flights.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    altitude_m: Mapped[float | None] = mapped_column(Float)
    speed_ms: Mapped[float | None] = mapped_column(Float)
    rate: Mapped[float | None] = mapped_column(Float)
    heading_deg: Mapped[float | None] = mapped_column(Float)
