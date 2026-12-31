"""Misuse and bad timing: what must not leak, get stuck or be left behind."""

import asyncio
import sqlite3

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import delete, event, inspect, select

from app.api.v1 import auth
from app.config import Settings, settings
from app.database import engine, worker_session
from app.models.user import User
from app.utils import storage as storage_module
from app.utils.storage import get_storage
from app.workers import runner
from tests.conftest import PASSWORD
from tests.test_web_flow import SCORE

DB_FILE = settings.DATABASE_URL.split("///")[1]


def uploads():
    folder = get_storage().base_path / "uploads"
    return set(folder.iterdir()) if folder.exists() else set()


@pytest.fixture
def held(client, sign_in, upload, monkeypatch):
    """An uploaded job that never starts."""
    monkeypatch.setattr("app.api.v1.jobs.dispatch", lambda job: None)

    def _held(email):
        headers = sign_in(email)
        return headers, upload(headers).json()["id"]

    return _held


def test_email_case_does_not_matter(client):
    register = lambda email: client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert register("Case@example.com").status_code == 201
    assert register("case@example.com").status_code == 409
    login = client.post("/api/v1/auth/login", json={"email": "cASE@example.com", "password": PASSWORD})
    assert login.status_code == 200


def test_two_sign_ups_at_once_give_one_account(client, monkeypatch):
    def slow_hash(password):
        with sqlite3.connect(DB_FILE) as db:
            db.execute(
                "INSERT INTO users (email, hashed_password, tier, is_active, is_verified)"
                " VALUES ('twice@example.com', 'x', 'FREE', 1, 0)"
            )
        return "x"

    monkeypatch.setattr(auth, "hash_password", slow_hash)
    response = client.post("/api/v1/auth/register", json={"email": "twice@example.com", "password": PASSWORD})
    assert response.status_code == 409


def test_a_huge_password_is_refused_cleanly(client, sign_in):
    sign_in("long@example.com")
    response = client.post("/api/v1/auth/login", json={"email": "long@example.com", "password": "a" * 5000})
    assert response.status_code == 422


def test_a_refresh_token_works_once_even_when_sent_twice_at_once(client, sign_in):
    sign_in("twin@example.com")
    token = client.cookies.get("refresh_token")

    async def refresh():
        async with worker_session() as db:
            try:
                await auth.refresh(Response(), None, token, None, db)
            except HTTPException as refused:
                return refused.status_code
            return 200

    async def both():
        return await asyncio.gather(refresh(), refresh())

    assert sorted(asyncio.run(both())) == [200, 401]


def test_the_example_secret_key_is_refused_outside_development():
    example = "your-super-secret-key-at-least-32-characters-long"
    with pytest.raises(ValueError):
        Settings(SECRET_KEY=example, DEBUG=False)
    assert Settings(SECRET_KEY=example, DEBUG=True)


def test_uploads_must_say_how_large_they_are(client):
    response = client.post("/api/v1/auth/login", content=(b"x" for _ in range(3)))
    assert response.status_code == 411


def test_r2_storage_is_not_mistaken_for_local(monkeypatch):
    for name, value in {"STORAGE_BACKEND": "r2", "S3_ACCESS_KEY": "a", "S3_SECRET_KEY": "b"}.items():
        monkeypatch.setattr(settings, name, value)
    assert isinstance(storage_module.get_storage_backend(), storage_module.S3Storage)


def test_a_playlist_named_mp3_is_refused(sign_in, upload):
    playlist = b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n"
    response = upload(sign_in("playlist@example.com"), "audio", "tune.mp3", "audio/mpeg", playlist)
    assert response.status_code == 400


@pytest.mark.parametrize(
    "name, start",
    [
        ("tune.flac", b"fLaC\0\0\0\x22"),
        ("no-tags.mp3", b"\xff\xfa\x90\x64"),
        ("iphone.m4a", b"\0\0\0\x1cftypM4A \0\0\0\0M4A isommp42"),
        ("android.m4a", b"\0\0\0\x18ftypmp42\0\0\0\0isommp42"),
        ("stray-bytes.pdf", b"\r\n%PDF-1.7"),
    ],
)
def test_real_recordings_and_pages_are_accepted(name, start):
    assert storage_module.validate_file_type(start + b"\0" * 300, name, "")


def test_titles_and_names_cannot_break_the_score_file(held, upload):
    headers, _ = held("title@example.com")
    job = upload(headers, name="a" * 600 + ".png", options='{"title": "Solo\\u000b No. 1\\u0000"}').json()
    assert job["title"] == "Solo No. 1"
    assert len(job["original_filename"]) <= 255 and job["original_filename"].endswith(".png")
    assert upload(headers, options='{"title": "%s"}' % ("a" * 201)).status_code == 422


@pytest.mark.parametrize("options", ['{"time_signature_hint": "4/0"}', '{"key_signature_hint": "H"}'])
def test_bad_audio_hints_are_refused(sign_in, upload, options):
    response = upload(sign_in("hints@example.com"), "audio", "a.wav", "audio/wav", b"RIFF\0\0\0\0WAVEfmt ", options)
    assert response.status_code == 422


def test_a_job_that_cannot_be_queued_is_not_left_behind(client, sign_in, upload, monkeypatch):
    def no_queue(job):
        raise ConnectionError("redis is down")

    monkeypatch.setattr("app.api.v1.jobs.dispatch", no_queue)
    headers, before = sign_in("queue@example.com"), uploads()
    assert upload(headers).status_code == 503
    assert client.get("/api/v1/jobs", headers=headers).json()["total"] == 0
    assert uploads() == before


def test_an_upload_that_outlives_its_account_is_not_kept(client, sign_in, upload, monkeypatch):
    from app.api.v1 import jobs

    save = jobs.save_upload_file

    async def slow_save(*args):
        key = await save(*args)
        async with worker_session() as db:
            await db.execute(delete(User).where(User.email == "gone@example.com"))
            await db.commit()
        return key

    headers, before = sign_in("gone@example.com"), uploads()
    monkeypatch.setattr(jobs, "save_upload_file", slow_save)
    with pytest.raises(Exception, match="FOREIGN KEY"):
        upload(headers)
    assert uploads() == before


def test_nothing_can_be_added_while_an_account_is_deleted(client, held, monkeypatch):
    from app.api.v1 import users

    headers, job_id = held("closing@example.com")
    remove = users.remove_job

    async def upload_meanwhile(job, db):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            with sqlite3.connect(DB_FILE, timeout=0) as other:
                other.execute("UPDATE jobs SET progress = 1")
        return await remove(job, db)

    monkeypatch.setattr(users, "remove_job", upload_meanwhile)
    assert client.delete("/api/v1/users/me", headers=headers).status_code == 200


def test_one_stuck_file_does_not_keep_the_others(client, held, upload, monkeypatch):
    headers, _ = held("stuck@example.com")
    upload(headers)
    storage, real_delete, failed = get_storage(), get_storage().delete, []

    async def flaky(key):
        if key.startswith("uploads/") and not failed:
            failed.append(storage.base_path / key)
            raise PermissionError(key)
        return await real_delete(key)

    before = uploads()
    monkeypatch.setattr(storage, "delete", flaky)
    assert client.delete("/api/v1/users/me", headers=headers).status_code == 200
    assert len(before - uploads()) == 1 and failed[0].exists()


def test_a_cancelled_job_that_then_fails_stays_cancelled(client, held, monkeypatch):
    headers, job_id = held("both@example.com")

    async def cancelled_then_broken(**kwargs):
        with sqlite3.connect(DB_FILE) as db:
            db.execute("UPDATE jobs SET status = 'CANCELLED' WHERE id = ?", (job_id.replace("-", ""),))
        raise RuntimeError("No staff lines found")

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: cancelled_then_broken)
    asyncio.run(runner._run_job(job_id))
    assert client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()["status"] == "cancelled"


def test_waiting_requests_do_not_hold_database_connections(client, held, monkeypatch):
    headers, job_id = held("pool@example.com")
    in_use = []
    take, give_back = lambda *_: in_use.append(1), lambda *_: in_use.pop()
    event.listen(engine.sync_engine, "checkout", take)
    event.listen(engine.sync_engine, "checkin", give_back)
    with client.websocket_connect(f"/api/v1/jobs/{job_id}/ws") as ws:
        ws.send_json({"token": headers["Authorization"].removeprefix("Bearer ")})
        ws.receive_json()
        client.portal.call(asyncio.sleep, 0.2)
        while_watching = len(in_use)
    asyncio.run(get_storage().put(f"outputs/{job_id}/score.musicxml", SCORE, ""))
    with sqlite3.connect(DB_FILE) as db:
        db.execute(
            "UPDATE jobs SET output_xml_storage_key = ? WHERE id = ?",
            (f"outputs/{job_id}/score.musicxml", job_id.replace("-", "")),
        )
    held_open = []
    monkeypatch.setattr("app.api.v1.jobs.engrave", lambda xml: held_open.append(len(in_use)) or b"%PDF")
    assert client.get(f"/api/v1/jobs/{job_id}/parts/trumpet/pdf", headers=headers).status_code == 200
    event.remove(engine.sync_engine, "checkout", take)
    event.remove(engine.sync_engine, "checkin", give_back)
    assert (while_watching, held_open) == (0, [0])


def test_signing_in_does_not_load_every_score(client, held):
    held("many@example.com")

    async def unloaded():
        async with worker_session() as db:
            user = await db.scalar(select(User).where(User.email == "many@example.com"))
            return inspect(user).unloaded

    assert {"jobs", "corrections", "api_keys"} <= asyncio.run(unloaded())


def test_a_stranger_cannot_reach_anything_of_yours(client, held, sign_in):
    owner, job_id = held("mine@example.com")
    key = client.post("/api/v1/auth/api-keys", headers=owner, json={"name": "ci"}).json()["id"]
    stranger, job = sign_in("theirs@example.com"), f"/api/v1/jobs/{job_id}"
    for method, path in [
        ("GET", job),
        ("POST", f"{job}/cancel"),
        ("DELETE", job),
        ("GET", f"{job}/parts/concert"),
        ("GET", f"{job}/parts/concert/xml"),
        ("GET", f"{job}/parts/concert/pdf"),
        ("DELETE", f"/api/v1/auth/api-keys/{key}"),
    ]:
        assert client.request(method, path, headers=stranger).status_code in (403, 404), path
    assert client.get("/api/v1/jobs", headers=stranger).json()["total"] == 0
    assert client.delete("/api/v1/users/me", headers=stranger).status_code == 200
    assert client.get(job, headers=owner).json()["status"] == "pending"
