"""
Shared fixtures. Every run gets its own database and storage folder.

Set TEST_DATABASE_URL to an empty postgresql+asyncpg:// database to test against PostgreSQL.
"""

import os
import tempfile
import time
from pathlib import Path

_work = Path(tempfile.mkdtemp(prefix="score_tests_"))
# Set before anything imports app.config, so a developer's .env is never used.
os.environ.update(
    SECRET_KEY="test-secret-key-that-is-at-least-32-chars-long",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{(_work / 'test.db').as_posix()}",
    LOCAL_STORAGE_PATH=str(_work / "storage"),
    JOB_RUNNER="inline",
    ENVIRONMENT="test",
    DEBUG="false",
    RATELIMIT_STORAGE_URI="memory://",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url

from app.config import settings
from app.main import app

# Stands in for another request using the database at the same time. It does not wait for locks.
_url = make_url(settings.DATABASE_URL)
_sqlite = _url.drivername.startswith("sqlite")
other_connection = create_engine(
    _url.set(drivername="sqlite" if _sqlite else "postgresql+psycopg2"),
    connect_args={"timeout": 0} if _sqlite else {"options": "-c lock_timeout=200"},
)

PASSWORD = "Valve-Oil-1902"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
def client():
    # https, because the refresh cookie is marked Secure outside debug mode.
    app.state.limiter.reset()
    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def sign_in(client):
    """Registers a user and returns the Authorization header for them."""

    def _sign_in(email: str) -> dict:
        client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
        response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _sign_in


@pytest.fixture
def upload(client):
    def _upload(headers, job_type="image", name="scan.png", mime="image/png", data=PNG, options="{}"):
        return client.post(
            "/api/v1/jobs",
            headers=headers,
            data={"job_type": job_type, "options": options},
            files={"file": (name, data, mime)},
        )

    return _upload


@pytest.fixture
def wait_for(client):
    """Polls a job until it stops running."""

    def _wait_for(job_id, headers, seconds=10):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            job = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
            if job["status"] in ("completed", "failed", "cancelled"):
                return job
            time.sleep(0.05)
        raise AssertionError(f"Job did not finish: {job}")

    return _wait_for
