"""Public-site content schemas: services, gallery, testimonials, metrics."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import MediaType, ServiceType
from app.schemas.common import Schema, Timestamped


class ServiceBase(Schema):
    slug: str = Field(min_length=1, max_length=140, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=500)
    body_md: str | None = None
    icon: str | None = Field(default=None, max_length=60)
    hero_image_url: str | None = Field(default=None, max_length=600)
    service_type: ServiceType = ServiceType.OTHER
    crops: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    price_from: float | None = Field(default=None, ge=0)
    price_unit: str | None = Field(default=None, max_length=40)
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=400)
    position: int = 0
    is_published: bool = True
    is_featured: bool = False


class ServiceCreate(ServiceBase):
    pass


class ServiceUpdate(Schema):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, min_length=1, max_length=500)
    body_md: str | None = None
    icon: str | None = Field(default=None, max_length=60)
    hero_image_url: str | None = Field(default=None, max_length=600)
    service_type: ServiceType | None = None
    crops: list[str] | None = None
    benefits: list[str] | None = None
    price_from: float | None = Field(default=None, ge=0)
    price_unit: str | None = Field(default=None, max_length=40)
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=400)
    position: int | None = None
    is_published: bool | None = None
    is_featured: bool | None = None


class ServiceOut(ServiceBase, Timestamped):
    id: uuid.UUID


class GalleryItemBase(Schema):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    media_type: MediaType = MediaType.IMAGE
    media_url: str = Field(min_length=1, max_length=600)
    poster_url: str | None = Field(default=None, max_length=600)
    file_key: str | None = Field(default=None, max_length=500)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    blur_data_url: str | None = None
    duration_seconds: int | None = Field(default=None, ge=0)
    service_type: ServiceType | None = None
    crop: str | None = Field(default=None, max_length=120)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    captured_at: date | None = None
    drone_model: str | None = Field(default=None, max_length=120)
    area_treated_ha: float | None = Field(default=None, ge=0)
    position: int = 0
    is_published: bool = True
    is_featured: bool = False


class GalleryItemCreate(GalleryItemBase):
    pass


class GalleryItemUpdate(Schema):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    media_type: MediaType | None = None
    media_url: str | None = Field(default=None, min_length=1, max_length=600)
    poster_url: str | None = Field(default=None, max_length=600)
    service_type: ServiceType | None = None
    crop: str | None = Field(default=None, max_length=120)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    captured_at: date | None = None
    drone_model: str | None = Field(default=None, max_length=120)
    area_treated_ha: float | None = Field(default=None, ge=0)
    position: int | None = None
    is_published: bool | None = None
    is_featured: bool | None = None


class GalleryItemOut(GalleryItemBase, Timestamped):
    id: uuid.UUID


class TestimonialOut(Schema):
    id: uuid.UUID
    author_name: str
    author_role: str | None = None
    quote: str
    rating: int | None = None
    avatar_url: str | None = None
    position: int


class SiteInfoResponse(BaseModel):
    """Everything the public site needs in a single request."""

    organization: dict[str, Any]
    services: list[ServiceOut]
    gallery: list[GalleryItemOut]
    testimonials: list[TestimonialOut]
    stats: dict[str, Any]


# ------------------------------------------------------------------- metrics
class MetricTile(BaseModel):
    key: str
    label: str
    value: float
    unit: str | None = None
    delta_pct: float | None = None
    trend: str | None = None
    link: str | None = None


class SeriesPoint(BaseModel):
    label: str
    value: float
    secondary: float | None = None


class BreakdownItem(BaseModel):
    key: str
    label: str
    value: float
    pct: float | None = None


class DashboardResponse(BaseModel):
    tiles: list[MetricTile]
    jobs_over_time: list[SeriesPoint]
    hectares_by_crop: list[BreakdownItem]
    jobs_by_status: list[BreakdownItem]
    volume_by_product: list[BreakdownItem]
    operator_performance: list[BreakdownItem]
    upcoming_jobs: list[dict[str, Any]]
    alerts: list[dict[str, Any]]
    generated_at: datetime
