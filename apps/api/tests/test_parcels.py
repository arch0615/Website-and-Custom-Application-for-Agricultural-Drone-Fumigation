"""Parcel CRUD and the geometry rules underneath it."""

from __future__ import annotations

from app.services import geo
from tests.conftest import login

VALID_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [[0.620, 41.610], [0.630, 41.610], [0.630, 41.618], [0.620, 41.618], [0.620, 41.610]]
    ],
}

SELF_INTERSECTING = {
    "type": "Polygon",
    "coordinates": [[[0.62, 41.61], [0.63, 41.62], [0.63, 41.61], [0.62, 41.62], [0.62, 41.61]]],
}

WRONG_CRS = {  # UTM metres, not degrees
    "type": "Polygon",
    "coordinates": [
        [
            [300000, 4600000],
            [301000, 4600000],
            [301000, 4601000],
            [300000, 4601000],
            [300000, 4600000],
        ]
    ],
}


def test_create_parcel_computes_area(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={"name": "Nueva Parcela", "geometry": VALID_POLYGON, "crop_type": "Trigo"},
        headers=headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["area_ha"] > 0
    assert body["centroid"] is not None
    assert body["geometry"]["type"] == "Polygon"


def test_area_matches_an_independent_calculation(client, world):
    """~1.11 km x ~0.89 km at this latitude is roughly 74 ha."""
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={"name": "Medición", "geometry": VALID_POLYGON},
        headers=headers,
    )
    area = response.json()["area_ha"]
    assert 70 < area < 80, f"unexpected area {area} ha"


def test_self_intersecting_polygon_is_repaired_or_rejected(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={"name": "Bowtie", "geometry": SELF_INTERSECTING},
        headers=headers,
    )
    # Either repaired into a valid polygon, or refused with a clear message.
    assert response.status_code in (201, 422)
    if response.status_code == 201:
        assert response.json()["area_ha"] > 0


def test_projected_coordinates_are_rejected(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={"name": "CRS incorrecto", "geometry": WRONG_CRS},
        headers=headers,
    )
    assert response.status_code == 422
    assert "WGS84" in response.json()["error"]["message"]


def test_non_polygon_geometry_is_rejected(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={"name": "Punto", "geometry": {"type": "Point", "coordinates": [0.62, 41.61]}},
        headers=headers,
    )
    assert response.status_code == 422


def test_duplicate_code_is_rejected(client, world):
    headers = login(client, "admin.a@test.example")
    payload = {"name": "Con código", "code": "P-100", "geometry": VALID_POLYGON}
    assert client.post("/api/v1/parcels", json=payload, headers=headers).status_code == 201
    second = client.post("/api/v1/parcels", json=payload, headers=headers)
    assert second.status_code == 409


def test_search_filter_and_pagination(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.get("/api/v1/parcels?q=A1&page=1&page_size=10", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1
    assert all("A1" in item["name"] for item in body["items"])


def test_filter_by_crop(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.get("/api/v1/parcels?crop_type=Ma", headers=headers)
    assert response.status_code == 200
    assert len(response.json()["items"]) >= 1


def test_geometry_update_archives_the_previous_version(client, world, db):
    from app.models.parcel import ParcelGeometryHistory

    headers = login(client, "admin.a@test.example")
    parcel_id = world["parcel_a1"].id

    response = client.put(
        f"/api/v1/parcels/{parcel_id}/geometry",
        json={"geometry": VALID_POLYGON, "reason": "Rectificación de linde"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["geometry_version"] == 2

    history = (
        db.query(ParcelGeometryHistory).filter(ParcelGeometryHistory.parcel_id == parcel_id).all()
    )
    assert len(history) == 1, "the previous boundary must be retained as evidence"


def test_buffer_zone_reduces_the_sprayable_area(client, world):
    headers = login(client, "admin.a@test.example")
    parcel_id = world["parcel_a1"].id

    before = client.get(f"/api/v1/parcels/{parcel_id}", headers=headers).json()
    response = client.post(
        f"/api/v1/parcels/{parcel_id}/zones",
        json=[
            {
                "kind": "BUFFER",
                "name": "Retranqueo a curso de agua",
                "buffer_distance_m": 15,
                "reason": "Banda de seguridad",
            }
        ],
        headers=headers,
    )
    assert response.status_code == 201

    after = client.get(f"/api/v1/parcels/{parcel_id}", headers=headers).json()
    assert after["sprayable_area_ha"] < before["area_ha"]
    assert len(after["zones"]) == 1


def test_delete_is_soft_and_restorable(client, world):
    headers = login(client, "admin.a@test.example")
    parcel_id = world["parcel_a2"].id

    assert client.delete(f"/api/v1/parcels/{parcel_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/parcels/{parcel_id}", headers=headers).status_code == 404
    assert client.post(f"/api/v1/parcels/{parcel_id}/restore", headers=headers).status_code == 200
    assert client.get(f"/api/v1/parcels/{parcel_id}", headers=headers).status_code == 200


def test_export_geojson(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.get("/api/v1/parcels/export?format=geojson", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 2


def test_export_csv_uses_spanish_excel_conventions(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.get("/api/v1/parcels/export?format=csv", headers=headers)
    assert response.status_code == 200
    text = response.content.decode("utf-8")
    assert text.startswith("﻿")  # BOM so Excel detects UTF-8
    assert ";" in text.splitlines()[0]


def test_import_preview_suggests_a_field_mapping(client, world, db, tmp_path):
    from app.services.storage import get_storage

    headers = login(client, "admin.a@test.example")
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": VALID_POLYGON,
                "properties": {"nombre": "Importada 1", "cultivo": "Cebada", "municipio": "Lleida"},
            }
        ],
    }
    import json

    key = "test/import.geojson"
    get_storage().put_object(key, json.dumps(payload).encode(), "application/geo+json")

    response = client.post(
        "/api/v1/parcels/import/preview",
        json={"file_key": key, "filename": "import.geojson"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["valid_count"] == 1
    assert body["suggested_mapping"]["name"] == "nombre"
    assert body["suggested_mapping"]["crop_type"] == "cultivo"


def test_geo_area_helper_is_accurate():
    """A one-degree-ish box near the equator, checked against a known value."""
    polygon = geo.validate_polygon(
        {
            "type": "Polygon",
            "coordinates": [[[0.0, 0.0], [0.01, 0.0], [0.01, 0.01], [0.0, 0.01], [0.0, 0.0]]],
        }
    )
    # 0.01 degrees ~ 1.11 km on both axes at the equator -> ~123 ha
    assert 120 < geo.area_hectares(polygon) < 126
