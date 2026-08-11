"""Prescription-map ingest: parse, validate, clip, and compute statistics.

The acceptance test for this module is not "does it import" but "does the
exported file load in the client's drone software". Formats are therefore
kept explicit and the failure messages actionable for a non-technical user.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree as ET

from shapely.geometry.base import BaseGeometry

from app.core.errors import GeometryError, ValidationError
from app.core.logging import get_logger
from app.models.enums import PrescriptionSourceFormat, RateUnit
from app.services import geo

logger = get_logger(__name__)

# Attribute names commonly carrying the rate value, in priority order.
RATE_FIELD_CANDIDATES = [
    "rate", "dosis", "dose", "tasa", "vra", "rx", "value", "volumen", "volume",
    "l_ha", "lha", "kg_ha", "kgha", "aplicacion", "application", "prescription",
]  # fmt: skip

MIN_RATE = 0.0
MAX_RATE = 2000.0
MIN_COVERAGE_PCT = 60.0


@dataclass(slots=True)
class ParsedZone:
    geometry: BaseGeometry
    rate: float
    area_ha: float
    label: str | None = None
    zone_index: int = 0

    @property
    def volume(self) -> float:
        return round(self.rate * self.area_ha, 3)


@dataclass(slots=True)
class ParseResult:
    zones: list[ParsedZone] = field(default_factory=list)
    rate_unit: RateUnit = RateUnit.L_HA
    source_format: PrescriptionSourceFormat = PrescriptionSourceFormat.GEOJSON
    rate_field: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def zone_count(self) -> int:
        return len(self.zones)

    @property
    def covered_area_ha(self) -> float:
        return round(sum(z.area_ha for z in self.zones), 4)

    @property
    def total_volume(self) -> float:
        return round(sum(z.volume for z in self.zones), 2)

    @property
    def min_rate(self) -> float | None:
        return min((z.rate for z in self.zones), default=None)

    @property
    def max_rate(self) -> float | None:
        return max((z.rate for z in self.zones), default=None)

    @property
    def avg_rate(self) -> float | None:
        """Area-weighted, not arithmetic: a 10 ha zone counts ten times a 1 ha one."""
        if not self.zones or not self.covered_area_ha:
            return None
        return round(self.total_volume / self.covered_area_ha, 3)


def detect_format(filename: str) -> PrescriptionSourceFormat:
    lower = filename.lower()
    if lower.endswith((".geojson", ".json")):
        return PrescriptionSourceFormat.GEOJSON
    if lower.endswith(".zip"):
        return PrescriptionSourceFormat.SHAPEFILE
    if lower.endswith((".kml", ".kmz")):
        return PrescriptionSourceFormat.KML
    if lower.endswith((".tif", ".tiff")):
        return PrescriptionSourceFormat.GEOTIFF
    if lower.endswith(".xml"):
        return PrescriptionSourceFormat.ISOXML
    raise ValidationError(
        "Formato no reconocido. Formatos admitidos: GeoJSON, shapefile (.zip), "
        "KML/KMZ, GeoTIFF e ISO-XML.",
        code="unsupported_format",
        details={"filename": filename},
    )


def guess_rate_field(properties: dict[str, Any]) -> str | None:
    """Find the attribute holding the rate, preferring exact known names."""
    lowered = {k.lower(): k for k in properties}
    for candidate in RATE_FIELD_CANDIDATES:
        if candidate in lowered:
            return lowered[candidate]
    for lower_key, original in lowered.items():
        if any(candidate in lower_key for candidate in RATE_FIELD_CANDIDATES):
            return original
    # Fall back to the first numeric attribute.
    for key, value in properties.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return key
    return None


def guess_rate_unit(field_name: str | None, properties: dict[str, Any]) -> RateUnit:
    haystack = " ".join([field_name or "", *[str(k) for k in properties]]).lower()
    if "kg" in haystack:
        return RateUnit.KG_HA
    return RateUnit.L_HA


def parse(
    raw: bytes,
    filename: str,
    *,
    parcel_geometry: BaseGeometry | None = None,
    rate_field: str | None = None,
    rate_unit: RateUnit | None = None,
    clip_to_parcel: bool = True,
) -> ParseResult:
    """Parse an uploaded prescription file into validated, clipped rate zones."""
    source_format = detect_format(filename)

    if source_format == PrescriptionSourceFormat.GEOTIFF:
        features = _features_from_geotiff(raw)
    elif source_format == PrescriptionSourceFormat.ISOXML:
        features = _features_from_isoxml(raw)
    else:
        features = geo.read_features(raw, filename)

    if not features:
        raise ValidationError(
            "El archivo no contiene ninguna geometría legible.", code="no_features"
        )

    first_props = features[0].get("properties") or {}
    resolved_field = rate_field or guess_rate_field(first_props)
    if resolved_field is None:
        raise ValidationError(
            "No se ha encontrado ningún campo numérico con la dosis. Indique "
            "explícitamente qué columna contiene la dosis.",
            code="rate_field_not_found",
            details={"available_fields": sorted(first_props.keys())},
        )

    result = ParseResult(
        source_format=source_format,
        rate_field=resolved_field,
        rate_unit=rate_unit or guess_rate_unit(resolved_field, first_props),
    )

    skipped_no_rate = 0
    skipped_outside = 0
    skipped_invalid = 0

    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}
        rate = _coerce_rate(properties.get(resolved_field))
        if rate is None:
            skipped_no_rate += 1
            continue
        if not MIN_RATE <= rate <= MAX_RATE:
            result.warnings.append(
                f"Zona {index + 1}: dosis {rate} fuera del rango admitido "
                f"({MIN_RATE}–{MAX_RATE}); se ha descartado."
            )
            skipped_invalid += 1
            continue

        try:
            polygon = geo.validate_polygon(feature.get("geometry") or {}, repair=True)
        except GeometryError:
            skipped_invalid += 1
            continue

        if parcel_geometry is not None and clip_to_parcel:
            clipped = geo.clip_to(polygon, parcel_geometry)
            if clipped is None:
                skipped_outside += 1
                continue
            polygon = clipped

        result.zones.append(
            ParsedZone(
                geometry=polygon,
                rate=round(rate, 3),
                area_ha=geo.area_hectares(polygon),
                label=_label_from(properties),
                zone_index=len(result.zones),
            )
        )

    if not result.zones:
        raise ValidationError(
            "Ninguna zona del archivo ha superado la validación. Compruebe que la "
            "capa está en WGS84 y que se solapa con la parcela seleccionada.",
            code="no_valid_zones",
            details={
                "skipped_no_rate": skipped_no_rate,
                "skipped_outside_parcel": skipped_outside,
                "skipped_invalid_geometry": skipped_invalid,
            },
        )

    if skipped_outside:
        result.warnings.append(
            f"{skipped_outside} zona(s) quedaban fuera de la parcela y se han descartado."
        )
    if skipped_no_rate:
        result.warnings.append(
            f"{skipped_no_rate} zona(s) no tenían valor en el campo '{resolved_field}'."
        )

    if parcel_geometry is not None:
        parcel_area = geo.area_hectares(parcel_geometry)
        if parcel_area:
            coverage = result.covered_area_ha / parcel_area * 100
            if coverage < MIN_COVERAGE_PCT:
                result.warnings.append(
                    f"La prescripción cubre solo el {coverage:.1f}% de la parcela. "
                    "Revise que no falten zonas."
                )

    return result


def _coerce_rate(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _label_from(properties: dict[str, Any]) -> str | None:
    for key in ("name", "nombre", "zona", "zone", "label", "id"):
        for prop_key, prop_value in properties.items():
            if prop_key.lower() == key and prop_value:
                return str(prop_value)[:120]
    return None


def _features_from_isoxml(raw: bytes) -> list[dict[str, Any]]:
    """Read ISO 11783-10 TaskData: treatment zones with their rates."""
    try:
        root = ET.fromstring(raw.decode("utf-8", errors="replace"))
    except ET.ParseError as exc:
        raise ValidationError(f"ISO-XML no válido: {exc}", code="invalid_isoxml") from exc

    features: list[dict[str, Any]] = []
    for tzn in root.iter("TZN"):
        rate = None
        for pdv in tzn.iter("PDV"):
            if pdv.get("A"):  # process data variable value
                try:
                    rate = float(pdv.get("B", "0")) / 100.0
                except ValueError:
                    rate = None
                break
        ring: list[list[float]] = []
        for pnt in tzn.iter("PNT"):
            try:
                ring.append([float(pnt.get("D", "0")), float(pnt.get("C", "0"))])
            except ValueError:
                continue
        if len(ring) >= 3:
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                    "properties": {"rate": rate, "name": tzn.get("C")},
                }
            )

    if not features:
        raise ValidationError(
            "El ISO-XML no contiene zonas de tratamiento (TZN) legibles.",
            code="isoxml_no_zones",
        )
    return features


def _features_from_geotiff(raw: bytes) -> list[dict[str, Any]]:
    """Classify a continuous raster into discrete rate zones.

    Requires rasterio; without it the user gets a clear instruction rather than
    an opaque ImportError.
    """
    try:
        import numpy as np
        import rasterio  # type: ignore[import-untyped]  # noqa: F401 - availability probe
        from rasterio.features import shapes  # type: ignore[import-untyped]
        from rasterio.io import MemoryFile  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ValidationError(
            "La lectura de GeoTIFF requiere el extra 'raster' (rasterio). "
            "Convierta el archivo a shapefile o GeoJSON, o instale la dependencia.",
            code="geotiff_unsupported",
        ) from exc

    with MemoryFile(raw) as memfile, memfile.open() as dataset:
        band = dataset.read(1, masked=True)
        valid = band.compressed()
        if valid.size == 0:
            raise ValidationError("El ráster no contiene datos válidos.", code="empty_raster")

        # Quantile classification into 5 zones keeps zone counts manageable.
        breaks = np.unique(np.quantile(valid, [0, 0.2, 0.4, 0.6, 0.8, 1.0]))
        classified = np.digitize(band.filled(np.nan), breaks[1:-1])
        class_means = {
            index: float(valid[(np.digitize(valid, breaks[1:-1]) == index)].mean())
            for index in np.unique(classified)
            if valid[(np.digitize(valid, breaks[1:-1]) == index)].size
        }

        transform_ = dataset.transform
        crs = dataset.crs
        features: list[dict[str, Any]] = []
        for geom, value in shapes(
            classified.astype("int32"), mask=~band.mask, transform=transform_
        ):
            rate = class_means.get(int(value))
            if rate is None:
                continue
            features.append(
                {"type": "Feature", "geometry": geom, "properties": {"rate": round(rate, 3)}}
            )

    if crs is not None and crs.to_epsg() not in (None, 4326):
        features = _reproject_features(features, crs.to_epsg())
    return features


def _reproject_features(features: list[dict[str, Any]], from_epsg: int) -> list[dict[str, Any]]:
    from pyproj import Transformer
    from shapely.geometry import mapping, shape
    from shapely.ops import transform as shp_transform

    transformer = Transformer.from_crs(f"EPSG:{from_epsg}", "EPSG:4326", always_xy=True).transform
    out: list[dict[str, Any]] = []
    for feature in features:
        try:
            geom = shp_transform(transformer, shape(feature["geometry"]))
        except Exception:
            continue
        out.append({**feature, "geometry": mapping(geom)})
    return out


# ------------------------------------------------------------------- exporters
def zones_to_geojson(zones: list[dict[str, Any]], rate_unit: str) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "properties": {"rate_unit": rate_unit},
        "features": [
            {
                "type": "Feature",
                "geometry": zone["geometry"],
                "properties": {
                    "zone": zone.get("zone_index"),
                    "rate": zone.get("rate"),
                    "area_ha": zone.get("area_ha"),
                    "volume": zone.get("volume"),
                    "unit": rate_unit,
                },
            }
            for zone in zones
        ],
    }


def zones_to_isoxml(zones: list[dict[str, Any]], name: str, rate_unit: str) -> str:  # noqa: ARG001
    """Minimal ISO 11783-10 TaskData for controllers that consume ISOBUS."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<ISO11783_TaskData VersionMajor="4" VersionMinor="0" '
        'ManagementSoftwareManufacturer="AgroDron" ManagementSoftwareVersion="1.0" '
        'DataTransferOrigin="1">',
        f'<TSK A="TSK1" B="{_xml_escape(name)}" G="1">',
        '<GRD A="1" B="1" C="1" D="1" E="1" F="1" G="1" H="1" I="1" J="1"/>',
    ]
    for index, zone in enumerate(zones, start=1):
        rate_scaled = round(float(zone.get("rate") or 0) * 100)
        parts.append(f'<TZN A="{index}" C="Zona {index}">')
        parts.append(f'<PDV A="0006" B="{rate_scaled}"/>')
        parts.append('<PLN A="1"><LSG A="1">')
        coords = zone["geometry"]["coordinates"][0]
        for lon, lat, *_ in coords:
            parts.append(f'<PNT A="1" C="{lat:.8f}" D="{lon:.8f}"/>')
        parts.append("</LSG></PLN></TZN>")
    parts.extend(["</TSK>", "</ISO11783_TaskData>"])
    return "\n".join(parts)


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
