from app.core.config import get_settings
from tests.conftest import PASSWORD

COOKIE = get_settings().refresh_cookie_name


async def test_get_me(auth_client):
    r = await auth_client.get("/api/v1/users/me")
    assert r.status_code == 200
    assert r.json()["email"] == "alice@example.com"
    assert r.json()["preferred_language"] == "en"


async def test_update_profile(auth_client):
    r = await auth_client.patch(
        "/api/v1/users/me",
        json={
            "full_name": "Alice Updated",
            "phone": "+92 300 1234567",
            "field_of_interest": "Software Engineering",
            "experience_level": "fresh_graduate",
            "preferred_language": "ur",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["full_name"] == "Alice Updated"
    assert body["preferred_language"] == "ur"
    assert body["experience_level"] == "fresh_graduate"


async def test_update_profile_cannot_change_role_or_email(auth_client):
    for payload in ({"role": "admin"}, {"email": "evil@example.com"}):
        r = await auth_client.patch("/api/v1/users/me", json=payload)
        assert r.status_code == 422
    assert (await auth_client.get("/api/v1/users/me")).json()["role"] == "candidate"


async def test_update_profile_invalid_values(auth_client):
    r = await auth_client.patch("/api/v1/users/me", json={"preferred_language": "fr"})
    assert r.status_code == 422
    r = await auth_client.patch("/api/v1/users/me", json={"phone": "<script>"})
    assert r.status_code == 422


async def test_change_password(auth_client):
    old_refresh = auth_client.cookies.get(COOKIE)
    r = await auth_client.post(
        "/api/v1/users/me/password",
        json={"current_password": PASSWORD, "new_password": "NewSecret456"},
    )
    assert r.status_code == 204

    # Existing sessions are revoked.
    auth_client.cookies.clear()
    auth_client.cookies.set(COOKIE, old_refresh, path="/api/v1/auth")
    r = await auth_client.post("/api/v1/auth/refresh")
    assert r.status_code == 401

    # Old password no longer works, new one does.
    login = "/api/v1/auth/login"
    bad = await auth_client.post(login, json={"email": "alice@example.com", "password": PASSWORD})
    assert bad.status_code == 401
    good = await auth_client.post(
        login, json={"email": "alice@example.com", "password": "NewSecret456"}
    )
    assert good.status_code == 200


async def test_change_password_wrong_current(auth_client):
    r = await auth_client.post(
        "/api/v1/users/me/password",
        json={"current_password": "Wrong1234", "new_password": "NewSecret456"},
    )
    assert r.status_code == 400
