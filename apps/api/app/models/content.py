"""Editable content for the public website: services and gallery items."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    Date,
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
from app.models.enums import MediaType, ServiceType


class Service(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """A service offered, rendered on /servicios and /servicios/[slug]."""

    __tablename__ = "services"
    __table_args__ = (UniqueConstraint("organization_id", "slug", name="uq_services_org_slug"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slug: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    body_md: Mapped[str | None] = mapped_column(Text)
    icon: Mapped[str | None] = mapped_column(String(60))
    hero_image_url: Mapped[str | None] = mapped_column(String(600))
    service_type: Mapped[ServiceType] = mapped_column(String(20), default=ServiceType.OTHER)

    crops: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    benefits: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    price_from: Mapped[float | None] = mapped_column(Float)
    price_unit: Mapped[str | None] = mapped_column(String(40))

    seo_title: Mapped[str | None] = mapped_column(String(200))
    seo_description: Mapped[str | None] = mapped_column(String(400))

    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class GalleryItem(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Photo or video shown in the public gallery.

    Video is referenced by an external streaming URL (Mux / Cloudinary / Bunny)
    rather than a self-hosted file: self-hosting raw MP4 breaks the load-speed
    requirement, so the model stores a provider URL plus a poster image.
    """

    __tablename__ = "gallery_items"
    __table_args__ = (Index("ix_gallery_items_org_published", "organization_id", "is_published"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    media_type: Mapped[MediaType] = mapped_column(String(10), default=MediaType.IMAGE)

    media_url: Mapped[str] = mapped_column(String(600), nullable=False)
    poster_url: Mapped[str | None] = mapped_column(String(600))
    file_key: Mapped[str | None] = mapped_column(String(500))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    blur_data_url: Mapped[str | None] = mapped_column(Text)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)

    service_type: Mapped[ServiceType | None] = mapped_column(String(20), index=True)
    crop: Mapped[str | None] = mapped_column(String(120), index=True)
    municipality: Mapped[str | None] = mapped_column(String(120))
    province: Mapped[str | None] = mapped_column(String(120))
    captured_at: Mapped[date | None] = mapped_column(Date)
    drone_model: Mapped[str | None] = mapped_column(String(120))
    area_treated_ha: Mapped[float | None] = mapped_column(Float)

    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Testimonial(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "testimonials"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_name: Mapped[str] = mapped_column(String(200), nullable=False)
    author_role: Mapped[str | None] = mapped_column(String(200))
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[int | None] = mapped_column(Integer)
    avatar_url: Mapped[str | None] = mapped_column(String(600))
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
