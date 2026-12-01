"""Test fixtures.

If MONGODB_URI_TEST is set, tests use that server. Otherwise a throwaway mongod
is downloaded/started via pymongo-inmemory (no Docker or Atlas needed).
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

_TMP_STORAGE = Path(tempfile.mkdtemp(prefix="smarthire-test-storage-"))
_inmemory = None

if os.environ.get("MONGODB_URI_TEST"):
    _uri = os.environ["MONGODB_URI_TEST"]
else:
    if sys.platform.startswith("linux"):
        # Ubuntu 26.04 has no official mongod build yet; the 24.04 build runs fine.
        # Only applied on Linux: elsewhere pymongo-inmemory picks the native build
        # (forcing "ubuntu" on Windows downloads a Linux ELF -> WinError 193).
        os.environ.setdefault("PYMONGOIM__OPERATING_SYSTEM", "ubuntu")
        os.environ.setdefault("PYMONGOIM__OS_VERSION", "24")
    os.environ.setdefault("PYMONGOIM__MONGO_VERSION", "8.0")
    from pymongo_inmemory import Mongod

    _inmemory = Mongod(None)
    _inmemory.start()
    _uri = _inmemory.connection_string

# Must be set before the app/settings are imported.
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "MONGODB_URI": _uri,
        "MONGODB_DB": "smarthire_test",
        "JWT_SECRET": "test-secret-key-that-is-long-enough",
        "BCRYPT_ROUNDS": "4",  # fast hashing in tests
        "RATE_LIMIT_ENABLED": "false",
        "STORAGE_BACKEND": "local",
        "LOCAL_STORAGE_DIR": str(_TMP_STORAGE),
        "MAX_RESUME_MB": "1",
        "LLM_PROVIDER": "fake",  # never call kie.ai from tests
        "STT_PROVIDER": "fake",  # no Whisper model in the default test run
        "VISION_PROVIDER": "fake",  # no TensorFlow model in the default test run
        "TTS_PROVIDER": "none",  # never call ElevenLabs from tests (tests inject a mock client)
    }
)

import httpx  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app.db import mongo  # noqa: E402
from app.main import app  # noqa: E402


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP_STORAGE, ignore_errors=True)
    if _inmemory is not None:
        _inmemory.stop()


@pytest.fixture(scope="session")
async def _app():
    # Default startup timeout is 5s; a cold first run (fresh mongod, uncompiled deps) can exceed it.
    async with LifespanManager(app, startup_timeout=60) as manager:
        yield manager.app
        await mongo.get_client().drop_database("smarthire_test")


@pytest.fixture
async def client(_app):
    db = mongo.get_db()
    for name in ("users", "resumes", "refresh_tokens", "interviews", "speech_takes", "vision_windows"):
        await db[name].delete_many({})
    transport = httpx.ASGITransport(app=_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


PASSWORD = "Secret123"


async def register(client, email="alice@example.com", password=PASSWORD, name="Alice Test"):
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": name},
    )


@pytest.fixture
async def auth_client(client):
    """A client that is registered and carries an Authorization header."""
    r = await register(client)
    assert r.status_code == 201, r.text
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return client
