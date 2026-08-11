"""Shared schema primitives."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

ORM = ConfigDict(from_attributes=True, populate_by_name=True)

_PASSWORD_RULES = [
    (r".{10,}", "al menos 10 caracteres"),
    (r"[a-z]", "una letra minúscula"),
    (r"[A-Z]", "una letra mayúscula"),
    (r"\d", "un número"),
]


class Schema(BaseModel):
    model_config = ORM


class Timestamped(Schema):
    created_at: datetime
    updated_at: datetime


class IdOnly(Schema):
    id: uuid.UUID


class MessageResponse(BaseModel):
    message: str
    ok: bool = True


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class GeoJSONGeometry(BaseModel):
    """A GeoJSON geometry object as it crosses the wire."""

    type: str = Field(examples=["Polygon"])
    coordinates: list[Any]

    @field_validator("type")
    @classmethod
    def _known_type(cls, v: str) -> str:
        allowed = {"Point", "LineString", "Polygon", "MultiPolygon"}
        if v not in allowed:
            raise ValueError(f"Tipo de geometría no admitido: {v}")
        return v

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "coordinates": self.coordinates}


def _as_geojson(value: Any) -> Any:
    """Accept a raw PostGIS geometry straight off the ORM and emit GeoJSON."""
    if value is None or isinstance(value, dict):
        return value
    from app.services import geo

    return geo.to_geojson(value)


def _as_lon_lat(value: Any) -> Any:
    """Accept a PostGIS point and emit [lon, lat]."""
    if value is None or isinstance(value, (list, tuple)):
        return value
    from app.services import geo

    point = geo.from_db(value)
    return [point.x, point.y] if point is not None else None


# Used wherever a response field is populated directly from a geometry column,
# so `model_validate(orm_object)` does not choke on the WKB element.
GeometryOut = Annotated[dict[str, Any] | None, BeforeValidator(_as_geojson)]
PointOut = Annotated[list[float] | None, BeforeValidator(_as_lon_lat)]


class BulkAction(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    action: str
    payload: dict[str, Any] | None = None


class BulkResult(BaseModel):
    requested: int
    succeeded: int
    failed: int
    errors: list[dict[str, str]] = Field(default_factory=list)


class PresignedUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    scope: str = Field(default="misc", max_length=40)


class PresignedUploadResponse(BaseModel):
    upload_url: str
    file_key: str
    method: str
    fields: dict[str, str]
    expires_in: int


def validate_password(value: str) -> str:
    missing = [label for pattern, label in _PASSWORD_RULES if not re.search(pattern, value)]
    if missing:
        raise ValueError("La contraseña debe contener " + ", ".join(missing) + ".")
    return value


def normalize_email(value: str) -> str:
    return value.strip().lower()
