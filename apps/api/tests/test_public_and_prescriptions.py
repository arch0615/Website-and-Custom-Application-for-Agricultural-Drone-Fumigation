"""The public quote form, and prescription-map ingest."""

from __future__ import annotations

import json

from app.services import prescription_parser
from tests.conftest import login

LEAD = {
    "name": "Ramon Vidal",
    "email": "ramon@example.com",
    "phone": "+34600111222",
    "preferred_contact": "EMAIL",
    "municipality": "Balaguer",
    "province": "Lleida",
    "crop_type": "Maíz",
    "approx_hectares": 34.0,
    "service_type": "HERBICIDE",
    "message": "Solicito presupuesto.",
    "consent_privacy": True,
    "consent_marketing": False,
}


# ------------------------------------------------------------------- lead form
def test_lead_submission_returns_a_reference(client, world):
    response = client.post("/api/v1/public/leads", json=LEAD)
    assert response.status_code == 201
    assert response.json()["reference_code"].startswith("REF-")


def test_lead_requires_privacy_consent(client, world):
    response = client.post("/api/v1/public/leads", json={**LEAD, "consent_privacy": False})
    assert response.status_code == 422


def test_phone_contact_requires_a_phone_number(client, world):
    response = client.post(
        "/api/v1/public/leads",
        json={**LEAD, "preferred_contact": "PHONE", "phone": None},
    )
    assert response.status_code == 422


def test_honeypot_silently_absorbs_bots(client, world):
    response = client.post("/api/v1/public/leads", json={**LEAD, "website": "http://spam.example"})
    # The bot gets a normal-looking answer; nothing is stored.
    assert response.status_code == 201

    headers = login(client, "admin.a@test.example")
    assert client.get("/api/v1/leads", headers=headers).json()["total"] == 0


def test_lead_appears_in_the_inbox(client, world):
    client.post("/api/v1/public/leads", json=LEAD)
    headers = login(client, "admin.a@test.example")
    body = client.get("/api/v1/leads", headers=headers).json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Ramon Vidal"


def test_lead_conversion_creates_a_customer_and_client_login(client, world):
    client.post("/api/v1/public/leads", json=LEAD)
    headers = login(client, "admin.a@test.example")
    lead_id = client.get("/api/v1/leads", headers=headers).json()["items"][0]["id"]

    response = client.post(
        f"/api/v1/leads/{lead_id}/convert",
        json={"create_user_account": True},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["customer_id"]
    assert body["user_id"]

    customers = client.get("/api/v1/customers", headers=headers).json()
    assert any(c["name"] == "Ramon Vidal" for c in customers["items"])


def test_lead_cannot_be_converted_twice(client, world):
    client.post("/api/v1/public/leads", json=LEAD)
    headers = login(client, "admin.a@test.example")
    lead_id = client.get("/api/v1/leads", headers=headers).json()["items"][0]["id"]

    client.post(f"/api/v1/leads/{lead_id}/convert", json={}, headers=headers)
    second = client.post(f"/api/v1/leads/{lead_id}/convert", json={}, headers=headers)
    assert second.status_code == 409


def test_public_site_endpoint_is_open(client, world):
    response = client.get("/api/v1/public/site")
    assert response.status_code == 200
    body = response.json()
    assert "organization" in body
    assert "services" in body
    assert "stats" in body


# --------------------------------------------------------------- prescriptions
def _upload(key: str, payload: dict) -> None:
    from app.services.storage import get_storage

    get_storage().put_object(key, json.dumps(payload).encode(), "application/geo+json")


def _zone(lon0: float, lat0: float, lon1: float, lat1: float, rate: float) -> dict:
    return {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]],
        },
        "properties": {"dosis": rate},
    }


def test_prescription_ingest_computes_statistics(client, world):
    headers = login(client, "admin.a@test.example")
    parcel = world["parcel_a1"]
    lon, lat = 0.62, 41.61

    payload = {
        "type": "FeatureCollection",
        "features": [
            _zone(lon - 0.002, lat - 0.002, lon, lat + 0.002, 2.0),
            _zone(lon, lat - 0.002, lon + 0.002, lat + 0.002, 3.0),
        ],
    }
    _upload("test/rx.geojson", payload)

    response = client.post(
        f"/api/v1/parcels/{parcel.id}/prescriptions",
        json={"file_key": "test/rx.geojson", "filename": "rx.geojson", "name": "VRA test"},
        headers=headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "READY"
    assert body["zone_count"] == 2
    assert body["min_rate"] == 2.0
    assert body["max_rate"] == 3.0
    assert body["total_volume"] > 0
    assert len(body["histogram"]) >= 1


def test_prescription_preview_does_not_persist(client, world):
    headers = login(client, "admin.a@test.example")
    parcel = world["parcel_a1"]
    _upload(
        "test/preview.geojson",
        {"type": "FeatureCollection", "features": [_zone(0.618, 41.608, 0.622, 41.612, 2.5)]},
    )

    response = client.post(
        f"/api/v1/parcels/{parcel.id}/prescriptions/preview",
        json={"file_key": "test/preview.geojson", "filename": "preview.geojson"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["rate_field"] == "dosis"

    listing = client.get("/api/v1/prescriptions", headers=headers).json()
    assert listing["total"] == 0


def test_malformed_file_fails_loudly_not_silently(client, world):
    from app.services.storage import get_storage

    headers = login(client, "admin.a@test.example")
    get_storage().put_object("test/bad.geojson", b"{not json", "application/json")

    response = client.post(
        f"/api/v1/parcels/{world['parcel_a1'].id}/prescriptions",
        json={"file_key": "test/bad.geojson", "filename": "bad.geojson"},
        headers=headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "FAILED"
    assert body["parse_error"]


def test_uniform_manual_prescription(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        f"/api/v1/parcels/{world['parcel_a1'].id}/prescriptions/manual",
        json={"name": "Dosis uniforme 2 L/ha", "uniform_rate": 2.0},
        headers=headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["zone_count"] == 1
    assert body["coverage_pct"] > 95


def test_new_version_deactivates_the_previous_one(client, world):
    headers = login(client, "admin.a@test.example")
    parcel_id = world["parcel_a1"].id

    first = client.post(
        f"/api/v1/parcels/{parcel_id}/prescriptions/manual",
        json={"name": "v1", "uniform_rate": 2.0},
        headers=headers,
    ).json()
    second = client.post(
        f"/api/v1/parcels/{parcel_id}/prescriptions/manual",
        json={"name": "v2", "uniform_rate": 2.5},
        headers=headers,
    ).json()

    assert second["version"] == first["version"] + 1
    refreshed = client.get(f"/api/v1/prescriptions/{first['id']}", headers=headers).json()
    assert refreshed["is_active"] is False


def test_export_isoxml(client, world):
    headers = login(client, "admin.a@test.example")
    prescription = client.post(
        f"/api/v1/parcels/{world['parcel_a1'].id}/prescriptions/manual",
        json={"name": "Export", "uniform_rate": 2.0},
        headers=headers,
    ).json()

    response = client.get(
        f"/api/v1/prescriptions/{prescription['id']}/export?format=isoxml", headers=headers
    )
    assert response.status_code == 200
    assert "ISO11783_TaskData" in response.text
    assert "<TZN" in response.text


def test_rate_field_detection():
    assert prescription_parser.guess_rate_field({"dosis": 2.0, "nombre": "a"}) == "dosis"
    assert prescription_parser.guess_rate_field({"RATE": 3}) == "RATE"
    assert prescription_parser.guess_rate_field({"volumen_l_ha": 4}) == "volumen_l_ha"
    assert prescription_parser.guess_rate_field({"nombre": "sin números"}) is None


def test_area_weighted_average_not_arithmetic():
    """A 10 ha zone at 1 L/ha and a 1 ha zone at 10 L/ha average 1.8, not 5.5."""
    from shapely.geometry import box

    result = prescription_parser.ParseResult()
    result.zones = [
        prescription_parser.ParsedZone(geometry=box(0, 0, 1, 1), rate=1.0, area_ha=10.0),
        prescription_parser.ParsedZone(geometry=box(2, 2, 3, 3), rate=10.0, area_ha=1.0),
    ]
    assert result.avg_rate == round(20.0 / 11.0, 3)
