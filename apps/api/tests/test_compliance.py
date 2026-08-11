"""Treatment register: immutability, signing, amendments and exports."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services import compliance
from tests.conftest import login

CHECKLIST = {
    "checklist_licence_valid": True,
    "checklist_product_correct": True,
    "checklist_tank_loaded": True,
    "checklist_weather_acceptable": True,
    "weather": {"wind_speed_ms": 1.4, "temperature_c": 19.0, "humidity_pct": 60.0},
}


def _completed_job(client, world, headers) -> dict:
    response = client.post(
        "/api/v1/jobs",
        json={
            "parcel_id": str(world["parcel_a1"].id),
            "product_id": str(world["product_a"].id),
            "drone_id": str(world["drone_a"].id),
            "assigned_operator_id": str(world["operator_a"].id),
            "service_type": "HERBICIDE",
            "dose": 2.0,
            "target_pest": "Malas hierbas",
            "scheduled_start": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "status": "SCHEDULED",
        },
        headers=headers,
    )
    job = response.json()
    client.post(f"/api/v1/jobs/{job['id']}/start", json=CHECKLIST, headers=headers)
    client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={"actual_area_ha": job["target_area_ha"], "actual_volume_l": 110.0},
        headers=headers,
    )
    return client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()


def test_record_is_created_automatically_with_the_legally_required_fields(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)

    record = client.get(
        f"/api/v1/treatment-records/{job['treatment_record_id']}", headers=headers
    ).json()

    # Every field an inspection asks for must be populated from the job.
    assert record["product_name"]
    assert record["registration_number"] == "ES-TEST-001"
    assert record["active_ingredient"]
    assert record["treated_area_ha"] > 0
    assert record["operator_name"]
    assert record["operator_licence_number"] == "ROPO-TEST-0001"
    assert record["drone_registration"] == "EC-UAS-TEST"
    assert record["wind_speed_ms"] == 1.4
    assert record["application_method"] == "AERIAL_UAS"
    assert record["pre_harvest_interval_days"] == 14
    assert record["reentry_datetime"] is not None
    assert record["record_hash"]
    assert record["integrity_valid"] is True


def test_there_is_no_create_endpoint(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post("/api/v1/treatment-records", json={}, headers=headers)
    assert response.status_code in (404, 405)


def test_there_is_no_delete_endpoint(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    response = client.delete(
        f"/api/v1/treatment-records/{job['treatment_record_id']}", headers=headers
    )
    assert response.status_code in (404, 405)


def test_record_can_be_edited_before_signing(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    response = client.patch(
        f"/api/v1/treatment-records/{job['treatment_record_id']}",
        json={"target_pest": "Cuscuta"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["target_pest"] == "Cuscuta"


def test_signing_freezes_the_record(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    record_id = job["treatment_record_id"]

    signed = client.post(f"/api/v1/treatment-records/{record_id}/sign", headers=headers)
    assert signed.status_code == 200
    assert signed.json()["is_signed"] is True
    assert signed.json()["signed_by_name"]

    blocked = client.patch(
        f"/api/v1/treatment-records/{record_id}", json={"target_pest": "Otro"}, headers=headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "record_signed"


def test_signing_twice_is_refused(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    record_id = job["treatment_record_id"]
    client.post(f"/api/v1/treatment-records/{record_id}/sign", headers=headers)
    again = client.post(f"/api/v1/treatment-records/{record_id}/sign", headers=headers)
    assert again.status_code == 409


def test_amendment_supersedes_rather_than_overwrites(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    record_id = job["treatment_record_id"]
    client.post(f"/api/v1/treatment-records/{record_id}/sign", headers=headers)

    amended = client.post(
        f"/api/v1/treatment-records/{record_id}/amend",
        json={
            "reason": "Corrección de la superficie tras revisión del vuelo.",
            "changes": {"treated_area_ha": 12.5},
        },
        headers=headers,
    )
    assert amended.status_code == 200
    body = amended.json()
    assert body["amended_from_id"] == record_id
    assert body["treated_area_ha"] == 12.5

    # The original survives, marked as superseded.
    original = client.get(f"/api/v1/treatment-records/{record_id}", headers=headers).json()
    assert original["superseded_at"] is not None
    assert original["is_current"] is False


def test_amendment_requires_a_substantive_reason(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    response = client.post(
        f"/api/v1/treatment-records/{job['treatment_record_id']}/amend",
        json={"reason": "error", "changes": {}},
        headers=headers,
    )
    assert response.status_code == 422


def test_tampering_is_detectable(client, world, db):
    from app.models.compliance import TreatmentRecord

    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)
    record = db.get(TreatmentRecord, job["treatment_record_id"])
    assert compliance.verify_integrity(record)

    # Simulate a direct database edit that bypasses the API.
    record.treated_area_ha = 999.0
    db.commit()
    assert not compliance.verify_integrity(record)


def test_csv_export_contains_the_register_columns(client, world):
    headers = login(client, "admin.a@test.example")
    _completed_job(client, world, headers)

    response = client.get("/api/v1/treatment-records/export/csv", headers=headers)
    assert response.status_code == 200
    header_line = response.content.decode("utf-8").splitlines()[0]
    for column in ("Nº registro", "Superficie tratada (ha)", "Nº licencia", "Viento (m/s)"):
        assert column in header_line


def test_field_notebook_renders(client, world):
    headers = login(client, "admin.a@test.example")
    _completed_job(client, world, headers)

    response = client.get("/api/v1/treatment-records/export/field-notebook", headers=headers)
    assert response.status_code == 200
    assert "Registro de tratamientos" in response.text


def test_certificate_renders(client, world):
    headers = login(client, "admin.a@test.example")
    job = _completed_job(client, world, headers)

    response = client.get(
        f"/api/v1/treatment-records/{job['treatment_record_id']}/certificate", headers=headers
    )
    assert response.status_code == 200
    assert "Certificado de tratamiento" in response.text
    assert "ROPO-TEST-0001" in response.text


def test_client_sees_only_their_own_records(client, world):
    admin_headers = login(client, "admin.a@test.example")
    _completed_job(client, world, admin_headers)

    client_headers = login(client, "cliente.a1@test.example")
    response = client.get("/api/v1/treatment-records", headers=client_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 1

    other_org = login(client, "admin.b@test.example")
    assert client.get("/api/v1/treatment-records", headers=other_org).json()["total"] == 0
