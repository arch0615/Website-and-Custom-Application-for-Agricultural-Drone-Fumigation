"""Cross-tenant isolation.

For every resource, organization B must be unable to read, update or delete
organization A's rows — and must receive 404, not 403, so the API never
confirms that another tenant's record exists.
"""

from __future__ import annotations

import pytest

from tests.conftest import login

# (path template, fixture key holding the id owned by org A)
SCOPED_RESOURCES = [
    ("/api/v1/parcels/{id}", "parcel_a1"),
    ("/api/v1/customers/{id}", "customer_a1"),
    ("/api/v1/products/{id}", "product_a"),
    ("/api/v1/drones/{id}", "drone_a"),
]


@pytest.mark.parametrize(("path", "fixture_key"), SCOPED_RESOURCES)
def test_foreign_tenant_cannot_read(client, world, path, fixture_key):
    headers = login(client, "admin.b@test.example")
    target = path.format(id=world[fixture_key].id)
    response = client.get(target, headers=headers)
    assert response.status_code == 404, f"{target} leaked to another tenant"


@pytest.mark.parametrize(("path", "fixture_key"), SCOPED_RESOURCES)
def test_foreign_tenant_cannot_update(client, world, path, fixture_key):
    headers = login(client, "admin.b@test.example")
    target = path.format(id=world[fixture_key].id)
    response = client.patch(target, json={"name": "Secuestrada"}, headers=headers)
    assert response.status_code in (404, 422)


@pytest.mark.parametrize(("path", "fixture_key"), SCOPED_RESOURCES)
def test_foreign_tenant_cannot_delete(client, world, path, fixture_key):
    headers = login(client, "admin.b@test.example")
    target = path.format(id=world[fixture_key].id)
    response = client.delete(target, headers=headers)
    assert response.status_code == 404


def test_list_endpoints_only_return_own_rows(client, world):
    headers = login(client, "admin.b@test.example")
    response = client.get("/api/v1/parcels", headers=headers)
    assert response.status_code == 200
    names = {item["name"] for item in response.json()["items"]}
    assert names == {"Parcela B1"}


def test_client_user_sees_only_their_own_customer_parcels(client, world):
    """A farmer must never see another farmer's plots inside the same company."""
    headers = login(client, "cliente.a1@test.example")
    response = client.get("/api/v1/parcels", headers=headers)
    assert response.status_code == 200
    names = {item["name"] for item in response.json()["items"]}
    assert names == {"Parcela A1"}
    assert "Parcela A2" not in names


def test_client_user_cannot_open_a_sibling_customers_parcel(client, world):
    headers = login(client, "cliente.a1@test.example")
    response = client.get(f"/api/v1/parcels/{world['parcel_a2'].id}", headers=headers)
    assert response.status_code == 404


def test_client_user_cannot_create_parcels(client, world):
    headers = login(client, "cliente.a1@test.example")
    response = client.post(
        "/api/v1/parcels",
        json={
            "name": "Intento",
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[0.6, 41.6], [0.61, 41.6], [0.61, 41.61], [0.6, 41.61], [0.6, 41.6]]
                ],
            },
        },
        headers=headers,
    )
    assert response.status_code == 403


def test_viewer_cannot_write(client, world):
    headers = login(client, "consulta.a@test.example")
    response = client.patch(
        f"/api/v1/parcels/{world['parcel_a1'].id}",
        json={"name": "Renombrada"},
        headers=headers,
    )
    assert response.status_code == 403


def test_viewer_can_read(client, world):
    headers = login(client, "consulta.a@test.example")
    response = client.get(f"/api/v1/parcels/{world['parcel_a1'].id}", headers=headers)
    assert response.status_code == 200


def test_operator_cannot_manage_users(client, world):
    headers = login(client, "operador.a@test.example")
    response = client.post(
        "/api/v1/users/invite",
        json={"email": "nuevo@test.example", "full_name": "Nuevo", "role": "OPERATOR"},
        headers=headers,
    )
    assert response.status_code == 403


def test_org_admin_cannot_create_organizations(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post("/api/v1/organizations", json={"name": "Org Pirata"}, headers=headers)
    assert response.status_code == 403
