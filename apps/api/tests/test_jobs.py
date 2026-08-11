"""Job lifecycle: the state machine, compliance guardrails and the register."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models.enums import JobStatus
from app.services import jobstate
from tests.conftest import login

CHECKLIST = {
    "checklist_licence_valid": True,
    "checklist_product_correct": True,
    "checklist_tank_loaded": True,
    "checklist_weather_acceptable": True,
}


def _create_job(client, world, headers, **overrides) -> dict:
    payload = {
        "parcel_id": str(world["parcel_a1"].id),
        "product_id": str(world["product_a"].id),
        "drone_id": str(world["drone_a"].id),
        "assigned_operator_id": str(world["operator_a"].id),
        "service_type": "HERBICIDE",
        "dose": 2.0,
        "scheduled_start": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "status": "SCHEDULED",
    }
    payload.update(overrides)
    response = client.post("/api/v1/jobs", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# ------------------------------------------------------------------ state machine
def test_state_machine_rejects_illegal_transitions():
    assert jobstate.can_transition(JobStatus.DRAFT, JobStatus.SCHEDULED)
    assert not jobstate.can_transition(JobStatus.DRAFT, JobStatus.COMPLETED)
    assert not jobstate.can_transition(JobStatus.VERIFIED, JobStatus.IN_PROGRESS)
    assert not jobstate.can_transition(JobStatus.CANCELLED, JobStatus.SCHEDULED)


def test_job_code_is_sequential(client, world):
    headers = login(client, "admin.a@test.example")
    first = _create_job(client, world, headers)
    second = _create_job(client, world, headers)
    assert first["code"].endswith("0001")
    assert second["code"].endswith("0002")


def test_created_job_records_an_event(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    detail = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()
    assert any(event["action"] == "created" for event in detail["events"])


def test_target_area_excludes_buffer_zones(client, world):
    headers = login(client, "admin.a@test.example")
    parcel_id = world["parcel_a1"].id
    client.post(
        f"/api/v1/parcels/{parcel_id}/zones",
        json=[{"kind": "BUFFER", "buffer_distance_m": 20, "name": "Retranqueo"}],
        headers=headers,
    )
    job = _create_job(client, world, headers)
    assert job["target_area_ha"] < world["parcel_a1"].area_ha


def test_cannot_start_a_draft(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers, status="DRAFT", scheduled_start=None)
    response = client.post(f"/api/v1/jobs/{job['id']}/start", json=CHECKLIST, headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"


def test_incomplete_checklist_blocks_the_start(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={**CHECKLIST, "checklist_tank_loaded": False},
        headers=headers,
    )
    assert response.status_code == 422


# ------------------------------------------------------------ compliance guardrails
def test_expired_operator_licence_blocks_the_start(client, world, db):
    from datetime import date

    from app.models.identity import OperatorProfile

    profile = (
        db.query(OperatorProfile).filter(OperatorProfile.user_id == world["operator_a"].id).one()
    )
    profile.licence_expiry = date.today() - timedelta(days=1)
    db.commit()

    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={**CHECKLIST, "weather": {"wind_speed_ms": 1.0}},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "compliance_blocked"
    codes = [b["code"] for b in response.json()["error"]["details"]["blockers"]]
    assert "operator_licence_expired" in codes


def test_product_not_authorized_for_the_crop_blocks_the_start(client, world, db):
    from app.models.catalog import Product

    product = db.get(Product, world["product_a"].id)
    product.authorized_crops = ["Viña"]  # the parcel grows maize
    db.commit()

    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={**CHECKLIST, "weather": {"wind_speed_ms": 1.0}},
        headers=headers,
    )
    assert response.status_code == 409
    codes = [b["code"] for b in response.json()["error"]["details"]["blockers"]]
    assert "product_crop_not_authorized" in codes


def test_wind_above_the_limit_blocks_the_start(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={**CHECKLIST, "weather": {"wind_speed_ms": 9.5}},
        headers=headers,
    )
    assert response.status_code == 409
    codes = [b["code"] for b in response.json()["error"]["details"]["blockers"]]
    assert "wind_above_limit" in codes


def test_wind_override_requires_a_reason_and_is_recorded(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={
            **CHECKLIST,
            "weather": {"wind_speed_ms": 9.5},
            "wind_override_reason": "Racha puntual; aplicación en franja protegida.",
        },
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["wind_override_reason"]


def test_dose_outside_the_authorized_range_blocks_the_start(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers, dose=99.0)
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start",
        json={**CHECKLIST, "weather": {"wind_speed_ms": 1.0}},
        headers=headers,
    )
    assert response.status_code == 409
    codes = [b["code"] for b in response.json()["error"]["details"]["blockers"]]
    assert "dose_out_of_range" in codes


# ----------------------------------------------------------------------- lifecycle
def _start(client, headers, job_id):
    return client.post(
        f"/api/v1/jobs/{job_id}/start",
        json={
            **CHECKLIST,
            "weather": {"wind_speed_ms": 1.5, "temperature_c": 20, "humidity_pct": 55},
        },
        headers=headers,
    )


def test_full_lifecycle_produces_a_treatment_record(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)

    assert _start(client, headers, job["id"]).status_code == 200

    completed = client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={"actual_area_ha": job["target_area_ha"], "actual_volume_l": 120.0},
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["has_treatment_record"] is True

    verified = client.post(f"/api/v1/jobs/{job['id']}/verify", json={}, headers=headers)
    assert verified.status_code == 200
    assert verified.json()["status"] == "VERIFIED"


def test_large_deviation_requires_an_explanation(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    _start(client, headers, job["id"])

    response = client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={"actual_area_ha": job["target_area_ha"] * 0.5},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "deviation_reason_required"


def test_partial_completion_can_generate_a_followup(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    _start(client, headers, job["id"])

    client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={
            "actual_area_ha": job["target_area_ha"] * 0.6,
            "deviation_reason": "Avería del equipo a mitad de vuelo.",
            "create_followup_for_remainder": True,
        },
        headers=headers,
    )
    jobs = client.get("/api/v1/jobs", headers=headers).json()["items"]
    assert len(jobs) == 2


def test_completed_job_cannot_be_deleted(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    _start(client, headers, job["id"])
    client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={"actual_area_ha": job["target_area_ha"]},
        headers=headers,
    )

    response = client.delete(f"/api/v1/jobs/{job['id']}", headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "job_legally_locked"


def test_verified_job_is_immutable(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)
    _start(client, headers, job["id"])
    client.post(
        f"/api/v1/jobs/{job['id']}/complete",
        json={"actual_area_ha": job["target_area_ha"]},
        headers=headers,
    )
    client.post(f"/api/v1/jobs/{job['id']}/verify", json={}, headers=headers)

    response = client.patch(f"/api/v1/jobs/{job['id']}", json={"notes": "cambio"}, headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "job_locked"


def test_draft_can_be_deleted(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers, status="DRAFT", scheduled_start=None)
    assert client.delete(f"/api/v1/jobs/{job['id']}", headers=headers).status_code == 200


def test_hold_and_resume(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)

    held = client.post(
        f"/api/v1/jobs/{job['id']}/hold",
        json={"reason": "Cliente pide aplazar"},
        headers=headers,
    )
    assert held.json()["status"] == "ON_HOLD"

    resumed = client.post(f"/api/v1/jobs/{job['id']}/resume", headers=headers)
    assert resumed.json()["status"] == "SCHEDULED"


def test_scheduling_conflict_is_detected(client, world):
    headers = login(client, "admin.a@test.example")
    slot = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    _create_job(client, world, headers, scheduled_start=slot)
    second = _create_job(client, world, headers, status="DRAFT", scheduled_start=None)

    response = client.post(
        f"/api/v1/jobs/{second['id']}/schedule",
        json={
            "scheduled_start": slot,
            "assigned_operator_id": str(world["operator_a"].id),
            "drone_id": str(world["drone_a"].id),
        },
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "schedule_conflict"


def test_scheduling_conflict_can_be_forced(client, world):
    headers = login(client, "admin.a@test.example")
    slot = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    _create_job(client, world, headers, scheduled_start=slot)
    second = _create_job(client, world, headers, status="DRAFT", scheduled_start=None)

    response = client.post(
        f"/api/v1/jobs/{second['id']}/schedule",
        json={
            "scheduled_start": slot,
            "assigned_operator_id": str(world["operator_a"].id),
            "force": True,
        },
        headers=headers,
    )
    assert response.status_code == 200


def test_client_can_request_a_job_but_only_as_draft(client, world):
    headers = login(client, "cliente.a1@test.example")
    response = client.post(
        "/api/v1/jobs/request",
        json={"parcel_id": str(world["parcel_a1"].id), "service_type": "FUNGICIDE"},
        headers=headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "DRAFT"
    assert body["is_client_request"] is True


def test_client_cannot_start_a_job(client, world):
    admin_headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, admin_headers)

    client_headers = login(client, "cliente.a1@test.example")
    response = client.post(
        f"/api/v1/jobs/{job['id']}/start", json=CHECKLIST, headers=client_headers
    )
    assert response.status_code == 403


def test_preflight_reports_without_changing_state(client, world):
    headers = login(client, "admin.a@test.example")
    job = _create_job(client, world, headers)

    response = client.get(f"/api/v1/jobs/{job['id']}/preflight", headers=headers)
    assert response.status_code == 200
    assert "passed" in response.json()
    assert client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()["status"] == "SCHEDULED"
