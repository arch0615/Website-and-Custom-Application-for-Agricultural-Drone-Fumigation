"""Authentication, session rotation and account-lifecycle behaviour."""

from __future__ import annotations

from tests.conftest import PASSWORD, login


def test_login_returns_token_and_profile(client, world):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "admin.a@test.example"
    assert body["user"]["role"] == "ORG_ADMIN"
    assert "parcel:write" in body["user"]["permissions"]
    assert body["csrf_token"]


def test_login_sets_httponly_cookies(client, world):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": PASSWORD},
    )
    cookies = response.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("ad_access="))
    csrf = next(c for c in cookies if c.startswith("ad_csrf="))
    assert "HttpOnly" in access
    # The CSRF cookie must stay readable by JavaScript for the double-submit check.
    assert "HttpOnly" not in csrf


def test_wrong_password_is_rejected(client, world):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": "incorrecta"},
    )
    assert response.status_code == 401


def test_unknown_account_gives_the_same_message_as_a_wrong_password(client, world):
    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "nadie@test.example", "password": PASSWORD},
    )
    wrong = client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": "incorrecta"},
    )
    # Identical responses: the API must not confirm which accounts exist.
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]


def test_me_requires_authentication(client, world):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_returns_the_caller(client, world):
    headers = login(client, "operador.a@test.example")
    response = client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["role"] == "OPERATOR"


def test_refresh_rotates_the_token(client, world):
    client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": PASSWORD},
    )
    first = client.cookies.get("ad_refresh")
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    assert client.cookies.get("ad_refresh") != first


def test_refresh_token_reuse_kills_the_session_family(client, world):
    client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": PASSWORD},
    )
    stolen = client.cookies.get("ad_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200

    client.cookies.set("ad_refresh", stolen)
    replay = client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_reuse"


def test_weak_password_is_rejected_on_reset(client, world):
    response = client.post(
        "/api/v1/auth/reset-password", json={"token": "x" * 20, "password": "corta"}
    )
    assert response.status_code == 422


def test_forgot_password_never_reveals_whether_the_account_exists(client, world):
    known = client.post("/api/v1/auth/forgot-password", json={"email": "admin.a@test.example"})
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nadie@test.example"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


def test_change_password_requires_the_current_one(client, world):
    headers = login(client, "admin.a@test.example")
    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "incorrecta", "new_password": "NuevaClave123!"},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "wrong_password"


def test_logout_clears_the_session(client, world):
    headers = login(client, "admin.a@test.example")
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_csrf_token_required_for_cookie_authenticated_mutations(client, world):
    client.post(
        "/api/v1/auth/login",
        json={"email": "admin.a@test.example", "password": PASSWORD},
    )
    # Cookie present, CSRF header absent: the mutation must be refused.
    response = client.post("/api/v1/customers", json={"name": "Nuevo Cliente"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
