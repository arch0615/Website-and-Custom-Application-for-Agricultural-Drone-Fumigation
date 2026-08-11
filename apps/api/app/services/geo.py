"""Geometry validation, measurement and conversion.

Everything is stored in EPSG:4326. Areas are computed on an equal-area
projection rather than in degrees, so hectares are real hectares.
"""

from __future__ import annotations

import json
import math
import zipfile
from io import BytesIO
from typing import Any
from xml.etree import ElementTree as ET

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform, unary_union
from shapely.validation import explain_validity, make_valid

from app.core.errors import GeometryError

WGS84 = 4326
# Bounds sanity check: reject obviously bogus coordinates early.
MIN_AREA_HA = 0.0001
MAX_AREA_HA = 100_000.0
EARTH_RADIUS_M = 6_371_008.8


# --------------------------------------------------------------------- measurement
def _equal_area_transformer(geom: BaseGeometry) -> Any:  # pyproj's types are loose
    """Lambert Azimuthal Equal Area centred on the geometry: accurate for a
    single field regardless of where on Earth it sits."""
    from pyproj import CRS, Transformer

    centroid = geom.centroid
    crs = CRS.from_proj4(
        f"+proj=laea +lat_0={centroid.y} +lon_0={centroid.x} +x_0=0 +y_0=0 "
        "+datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform


def area_hectares(geom: BaseGeometry) -> float:
    """Area in hectares. Falls back to a spherical approximation if pyproj is
    unavailable, so the API still works in a minimal environment."""
    if geom.is_empty:
        return 0.0
    try:
        projected = transform(_equal_area_transformer(geom), geom)
        return round(projected.area / 10_000.0, 4)
    except Exception:
        return round(_spherical_area_m2(geom) / 10_000.0, 4)


def _spherical_area_m2(geom: BaseGeometry) -> float:
    polygons = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    total = 0.0
    for poly in polygons:
        total += abs(_ring_area(list(poly.exterior.coords)))
        for interior in poly.interiors:
            total -= abs(_ring_area(list(interior.coords)))
    return total


def _ring_area(coords: list[tuple[float, ...]]) -> float:
    if len(coords) < 4:
        return 0.0
    total = 0.0
    for i in range(len(coords) - 1):
        lon1, lat1 = math.radians(coords[i][0]), math.radians(coords[i][1])
        lon2, lat2 = math.radians(coords[i + 1][0]), math.radians(coords[i + 1][1])
        total += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return total * EARTH_RADIUS_M * EARTH_RADIUS_M / 2.0


def perimeter_metres(geom: BaseGeometry) -> float:
    try:
        return round(transform(_equal_area_transformer(geom), geom).length, 2)
    except Exception:
        return 0.0


def buffer_metres(geom: BaseGeometry, distance_m: float) -> BaseGeometry:
    """Buffer in metres by projecting, buffering, and projecting back."""
    from pyproj import CRS, Transformer

    centroid = geom.centroid
    crs = CRS.from_proj4(
        f"+proj=laea +lat_0={centroid.y} +lon_0={centroid.x} +x_0=0 +y_0=0 "
        "+datum=WGS84 +units=m +no_defs"
    )
    fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
    return transform(back, transform(fwd, geom).buffer(distance_m))


# --------------------------------------------------------------------- validation
def validate_polygon(geojson: dict[str, Any], *, repair: bool = True) -> Polygon:
    """Turn GeoJSON into a validated shapely Polygon or raise GeometryError."""
    if not isinstance(geojson, dict) or "type" not in geojson:
        raise GeometryError("La geometría debe ser un objeto GeoJSON válido.")

    if geojson.get("type") == "Feature":
        geojson = geojson.get("geometry") or {}
    if geojson.get("type") == "FeatureCollection":
        features = geojson.get("features") or []
        if not features:
            raise GeometryError("La colección GeoJSON no contiene geometrías.")
        geojson = features[0].get("geometry") or {}

    try:
        geom = shape(geojson)
    except Exception as exc:
        raise GeometryError(f"No se ha podido interpretar la geometría: {exc}") from exc

    if geom.is_empty:
        raise GeometryError("La geometría está vacía.")

    if isinstance(geom, MultiPolygon):
        merged = unary_union(geom)
        if isinstance(merged, MultiPolygon):
            # Keep the largest ring; a parcel is a single enclosure.
            merged = max(merged.geoms, key=lambda g: g.area)
        geom = merged

    if not isinstance(geom, Polygon):
        raise GeometryError(
            f"Se esperaba un polígono y se ha recibido '{geom.geom_type}'.",
            details={"received": geom.geom_type},
        )

    if not geom.is_valid:
        reason = explain_validity(geom)
        if not repair:
            raise GeometryError(f"Geometría no válida: {reason}")
        repaired = make_valid(geom)
        if isinstance(repaired, MultiPolygon):
            repaired = max(repaired.geoms, key=lambda g: g.area)
        if not isinstance(repaired, Polygon) or not repaired.is_valid:
            raise GeometryError(f"Geometría no válida y no reparable: {reason}")
        geom = repaired

    _assert_within_earth(geom)
    area = area_hectares(geom)
    if area < MIN_AREA_HA:
        raise GeometryError(f"La superficie ({area} ha) es demasiado pequeña para ser una parcela.")
    if area > MAX_AREA_HA:
        raise GeometryError(f"La superficie ({area} ha) supera el límite admitido.")

    return geom


def _assert_within_earth(geom: BaseGeometry) -> None:
    minx, miny, maxx, maxy = geom.bounds
    if not (
        -180 <= minx <= 180 and -180 <= maxx <= 180 and -90 <= miny <= 90 and -90 <= maxy <= 90
    ):
        raise GeometryError(
            "Las coordenadas están fuera de rango. ¿La geometría usa un CRS distinto de WGS84?",
            details={"bounds": [minx, miny, maxx, maxy]},
        )


# ------------------------------------------------------------------- conversions
def to_db(geom: BaseGeometry) -> Any:
    return from_shape(geom, srid=WGS84)


def from_db(value: Any) -> BaseGeometry | None:
    return to_shape(value) if value is not None else None


def to_geojson(value: Any) -> dict[str, Any] | None:
    geom = from_db(value) if not isinstance(value, BaseGeometry) else value
    return mapping(geom) if geom is not None else None  # type: ignore[arg-type]


def centroid_of(geom: BaseGeometry) -> Any:
    point = geom.representative_point() if not geom.centroid.within(geom) else geom.centroid
    return from_shape(point, srid=WGS84)


def bbox_of(geom: BaseGeometry) -> list[float]:
    return list(geom.bounds)


# ----------------------------------------------------------------- set operations
def subtract_zones(parcel: BaseGeometry, zones: list[BaseGeometry]) -> BaseGeometry:
    """Sprayable area = parcel minus every buffer/exclusion zone."""
    if not zones:
        return parcel
    result = parcel.difference(unary_union(zones))
    return result if not result.is_empty else parcel


def clip_to(geom: BaseGeometry, boundary: BaseGeometry) -> BaseGeometry | None:
    clipped = geom.intersection(boundary)
    if clipped.is_empty:
        return None
    if isinstance(clipped, MultiPolygon):
        clipped = max(clipped.geoms, key=lambda g: g.area)
    return clipped if isinstance(clipped, Polygon) else None


def overlap_ratio(a: BaseGeometry, b: BaseGeometry) -> float:
    if a.is_empty or b.is_empty:
        return 0.0
    inter = a.intersection(b)
    return 0.0 if inter.is_empty else inter.area / min(a.area, b.area)


# ------------------------------------------------------------------- file readers
def features_from_geojson(raw: bytes) -> list[dict[str, Any]]:
    data = json.loads(raw.decode("utf-8"))
    if data.get("type") == "FeatureCollection":
        return list(data.get("features") or [])
    if data.get("type") == "Feature":
        return [data]
    return [{"type": "Feature", "geometry": data, "properties": {}}]


def features_from_kml(raw: bytes) -> list[dict[str, Any]]:
    """Minimal KML polygon reader — no external dependency required."""
    ns = {"kml": "http://www.opengis.net/kml/2.2"}
    try:
        root = ET.fromstring(raw.decode("utf-8", errors="replace"))
    except ET.ParseError as exc:
        raise GeometryError(f"KML no válido: {exc}") from exc

    features: list[dict[str, Any]] = []
    placemarks = root.findall(".//kml:Placemark", ns) or root.findall(".//Placemark")
    for placemark in placemarks:
        name_el = placemark.find("kml:name", ns)
        if name_el is None:
            name_el = placemark.find("name")
        name = (name_el.text or "").strip() if name_el is not None else None

        coords_els = placemark.findall(".//kml:coordinates", ns) or placemark.findall(
            ".//coordinates"
        )
        for coords_el in coords_els:
            ring = _parse_kml_coordinates(coords_el.text or "")
            if len(ring) >= 4:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {"type": "Polygon", "coordinates": [ring]},
                        "properties": {"name": name},
                    }
                )
                break
    return features


def _parse_kml_coordinates(text: str) -> list[list[float]]:
    ring: list[list[float]] = []
    for token in text.replace("\n", " ").split():
        parts = token.split(",")
        if len(parts) >= 2:
            try:
                ring.append([float(parts[0]), float(parts[1])])
            except ValueError:
                continue
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return ring


def features_from_kmz(raw: bytes) -> list[dict[str, Any]]:
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        for name in archive.namelist():
            if name.lower().endswith(".kml"):
                return features_from_kml(archive.read(name))
    raise GeometryError("El archivo KMZ no contiene ningún KML.")


def features_from_shapefile_zip(raw: bytes) -> list[dict[str, Any]]:
    """Read a zipped shapefile. Requires geopandas/fiona; raises a clear,
    actionable error when the optional dependency is absent."""
    try:
        import geopandas as gpd  # type: ignore[import-untyped]
    except ImportError as exc:
        raise GeometryError(
            "La lectura de shapefiles requiere geopandas. Instale el extra 'geo' "
            "o convierta el archivo a GeoJSON/KML.",
            code="shapefile_unsupported",
        ) from exc

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            archive.extractall(tmp)
        shp = next(Path(tmp).rglob("*.shp"), None)
        if shp is None:
            raise GeometryError("El ZIP no contiene ningún archivo .shp.")
        gdf = gpd.read_file(shp)
        if gdf.crs is not None and gdf.crs.to_epsg() != WGS84:
            gdf = gdf.to_crs(epsg=WGS84)
        return json.loads(gdf.to_json())["features"]


def read_features(raw: bytes, filename: str) -> list[dict[str, Any]]:
    """Dispatch on file extension and return GeoJSON features."""
    lower = filename.lower()
    if lower.endswith((".geojson", ".json")):
        return features_from_geojson(raw)
    if lower.endswith(".kml"):
        return features_from_kml(raw)
    if lower.endswith(".kmz"):
        return features_from_kmz(raw)
    if lower.endswith(".zip"):
        return features_from_shapefile_zip(raw)
    raise GeometryError(
        "Formato no admitido. Use GeoJSON, KML, KMZ o un shapefile comprimido (.zip).",
        details={"filename": filename},
    )


# ------------------------------------------------------------------- exporters
def features_to_geojson(features: list[dict[str, Any]]) -> str:
    return json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False)


def polygon_to_kml(geom: BaseGeometry, name: str, description: str = "") -> str:
    coords = " ".join(f"{x},{y},0" for x, y in geom.exterior.coords)  # type: ignore[attr-defined]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<Placemark><name>{_xml_escape(name)}</name>"
        f"<description>{_xml_escape(description)}</description>"
        f"<Polygon><outerBoundaryIs><LinearRing><coordinates>{coords}"
        "</coordinates></LinearRing></outerBoundaryIs></Polygon>"
        "</Placemark></Document></kml>"
    )


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
