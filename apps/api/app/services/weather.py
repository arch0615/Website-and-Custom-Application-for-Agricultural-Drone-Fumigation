"""Weather lookup for the pre-flight check.

Conditions at the moment of application are both a safety control (spraying
above the wind limit causes drift) and a mandatory field of the treatment
register, so the value is fetched automatically and then confirmed by the
operator rather than typed from memory.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class WeatherObservation:
    wind_speed_ms: float | None = None
    wind_direction_deg: float | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    source: str = "manual"
    observed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.observed_at:
            data["observed_at"] = self.observed_at.isoformat()
        return data


def fetch(latitude: float, longitude: float) -> WeatherObservation:
    """Current conditions at a point. Returns an empty observation on failure —
    the operator can always enter values manually."""
    if settings.WEATHER_PROVIDER != "open-meteo":
        return WeatherObservation(source="unavailable")

    params: dict[str, str | float] = {
        "latitude": round(latitude, 4),
        "longitude": round(longitude, 4),
        "current": (
            "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m"
        ),
        "wind_speed_unit": "ms",
        "timezone": "UTC",
    }
    try:
        with httpx.Client(timeout=6.0) as client:
            response = client.get(settings.WEATHER_API_URL, params=params)
            response.raise_for_status()
            current = response.json().get("current", {})
    except Exception as exc:
        logger.warning("weather_fetch_failed", extra={"error": str(exc)})
        return WeatherObservation(source="unavailable")

    observed_at: datetime | None = None
    if raw_time := current.get("time"):
        try:
            observed_at = datetime.fromisoformat(raw_time)
        except ValueError:
            observed_at = None

    return WeatherObservation(
        wind_speed_ms=_as_float(current.get("wind_speed_10m")),
        wind_direction_deg=_as_float(current.get("wind_direction_10m")),
        temperature_c=_as_float(current.get("temperature_2m")),
        humidity_pct=_as_float(current.get("relative_humidity_2m")),
        precipitation_mm=_as_float(current.get("precipitation")),
        source=settings.WEATHER_PROVIDER,
        observed_at=observed_at,
    )


def _as_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def wind_direction_label(degrees: float | None) -> str | None:
    if degrees is None:
        return None
    points = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
              "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]  # fmt: skip
    return points[int((degrees % 360) / 22.5 + 0.5) % 16]


def exceeds_wind_limit(observation: WeatherObservation, limit_ms: float) -> bool:
    return observation.wind_speed_ms is not None and observation.wind_speed_ms > limit_ms
