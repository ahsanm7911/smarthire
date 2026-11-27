from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.db import mongo
from tests.conftest import PASSWORD, register

COOKIE = get_settings().refresh_cookie_name


async def test_register_success(client):
    r = await register(client, email="  Alice@Example.COM ")
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "alice@example.com"  # normalised
    assert body["user"]["role"] == "candidate"
    assert body["access_token"]
    assert "password_hash" not in body["user"]
    cookie = r.headers["set-cookie"].lower()
    assert COOKIE in cookie and "httponly" in cookie and "samesite=strict" in cookie

    stored = await mongo.get_db().users.find_one({"email": "alice@example.com"})
    assert stored["password_hash"].startswith("$2b$")
    assert PASSWORD not in str(stored)


async def test_register_duplicate_email(client):
    await register(client)
    r = await register(client, email="ALICE@example.com")
    assert r.status_code == 409


async def test_register_weak_password(client):
    for pw in ["short1", "allletters", "12345678"]:
        r = await register(client, password=pw)
        assert r.status_code == 422, pw


async def test_register_rejects_role_injection(client):
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": "x@example.com", "password": PASSWORD, "full_name": "X Y", "role": "admin"},
    )
    assert r.status_code == 422


async def test_login_success(client):
    await register(client)
    client.cookies.clear()
    r = await client.post(
        "/api/v1/auth/login", json={"email": "ALICE@example.com", "password": PASSWORD}
    )
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "alice@example.com"


async def test_login_wrong_password_and_unknown_email_look_identical(client):
    await register(client)
    bad_pw = await client.post(
        "/api/v1/auth/login", json={"email": "alice@example.com", "password": "Wrong1234"}
    )
    no_user = await client.post(
        "/api/v1/auth/login", json={"email": "bob@example.com", "password": "Wrong1234"}
    )
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json() == no_user.json()


async def test_refresh_rotates_token(client):
    await register(client)
    old_cookie = client.cookies.get(COOKIE)
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    assert r.json()["access_token"]
    new_cookie = client.cookies.get(COOKIE)
    assert new_cookie and new_cookie != old_cookie


async def test_refresh_reuse_revokes_all_sessions(client):
    await register(client)
    stolen = client.cookies.get(COOKIE)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 200
    legit = client.cookies.get(COOKIE)

    # Attacker replays the old (already rotated) token.
    client.cookies.clear()
    client.cookies.set(COOKIE, stolen, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401

    # The legitimate user's newer token is now revoked too.
    client.cookies.clear()
    client.cookies.set(COOKIE, legit, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401


async def test_refresh_without_cookie(client):
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_logout_revokes_refresh_token(client):
    await register(client)
    token = client.cookies.get(COOKIE)
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 204
    client.cookies.clear()
    client.cookies.set(COOKIE, token, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401


async def test_protected_route_requires_token(client):
    assert (await client.get("/api/v1/users/me")).status_code == 401
    r = await client.get("/api/v1/users/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


async def test_expired_access_token_rejected(client):
    r = await register(client)
    user_id = r.json()["user"]["id"]
    s = get_settings()
    expired = jwt.encode(
        {
            "sub": user_id,
            "role": "candidate",
            "type": "access",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )
    r = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


async def test_token_signed_with_other_secret_rejected(client):
    r = await register(client)
    forged = jwt.encode(
        {
            "sub": r.json()["user"]["id"],
            "role": "admin",
            "type": "access",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "attacker-secret-attacker-secret-xyz",
        algorithm="HS256",
    )
    r = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


async def test_security_headers_present(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["database"] is True
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
