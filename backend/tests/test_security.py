"""Misuse and bad timing: what must not leak, get stuck or be left behind."""

import asyncio
import io
import os
import threading
import xml.etree.ElementTree as ET
from uuid import UUID

import pytest
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, insert, inspect, select, update
from sqlalchemy.exc import OperationalError

from app.api.v1 import auth
from app.config import Settings, settings
from app.database import engine, worker_session
from app.main import app
from app.models.job import Job, JobStatus
from app.models.user import APIKey, User
from app.utils import storage as storage_module
from app.utils.storage import get_storage
from app.workers import runner
from tests.conftest import PASSWORD, other_connection
from tests.test_web_flow import SCORE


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
        with other_connection.begin() as db:
            db.execute(insert(User).values(email="twice@example.com", hashed_password="x"))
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
    with pytest.raises(Exception, match="(?i)foreign key"):
        upload(headers)
    assert uploads() == before


def test_nothing_can_be_added_while_an_account_is_deleted(client, held, monkeypatch):
    from app.api.v1 import users

    headers, job_id = held("closing@example.com")
    remove = users.remove_job

    async def upload_meanwhile(job, db):
        with pytest.raises(OperationalError, match="lock"), other_connection.begin() as other:
            other.execute(insert(APIKey).values(user_id=job.user_id, name="late", key_hash="x", key_prefix="x"))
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
        with other_connection.begin() as db:
            db.execute(update(Job).where(Job.id == UUID(job_id)).values(status=JobStatus.CANCELLED))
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
    with other_connection.begin() as db:
        key = f"outputs/{job_id}/score.musicxml"
        db.execute(update(Job).where(Job.id == UUID(job_id)).values(output_xml_storage_key=key))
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


@pytest.fixture
def slow_scan(client, sign_in, upload, monkeypatch):
    """A scan that reads its page until it is released, and prints a composer."""
    started, release, ran_on = threading.Event(), threading.Event(), []
    printed = b"<identification><creator type='composer'>C. Printed</creator></identification><part-list>"

    async def read(progress_callback, **kwargs):
        started.set()
        release.wait(10)
        await progress_callback("omr", 50, "[omr]")
        ran_on.append(True)
        return {"pdf_bytes": b"%PDF-", "xml_bytes": SCORE.replace(b"<part-list>", printed), "page_count": 1, "engine": "x"}

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: read)

    def _start(email):
        headers = sign_in(email)
        job_id = upload(headers).json()["id"]
        assert started.wait(5)
        return headers, job_id

    yield _start, release, ran_on
    release.set()
    runner.wait_until_idle()


def test_a_composer_typed_during_the_scan_is_kept(client, slow_scan, wait_for):
    start, release, _ = slow_scan
    headers, job_id = start("typed-early@example.com")
    client.patch(f"/api/v1/jobs/{job_id}", headers=headers, json={"composer": "B. Typed"})
    release.set()
    assert wait_for(job_id, headers)["options"]["composer"] == "B. Typed"


@pytest.fixture
def killed(monkeypatch):
    """Lets the app start again in this process as if the first server had been killed, which frees its storage."""
    monkeypatch.setattr("app.main.claim_storage", io.StringIO)


def test_closing_the_app_stops_its_scan(client, slow_scan, killed):
    start, release, ran_on = slow_scan
    _, job_id = start("closing@example.com")
    with TestClient(app):
        pass  # opens and closes the app once more
    release.set()
    runner.wait_until_idle()

    async def status():
        async with worker_session() as db:
            return (await db.get(Job, UUID(job_id))).status

    assert (asyncio.run(status()), ran_on) == (JobStatus.FAILED, [])


def test_closing_the_app_marks_waiting_scans_as_stopped(client, held):
    _, job_id = held("waiting@example.com")
    client.__exit__(None, None, None)

    async def status():
        async with worker_session() as db:
            return (await db.get(Job, UUID(job_id))).status

    try:
        assert asyncio.run(status()) == JobStatus.FAILED
    finally:
        client.__enter__()


def test_a_reader_that_exits_does_not_leave_the_scan_running(sign_in, upload, wait_for, monkeypatch):
    async def gives_up(**kwargs):
        raise SystemExit("Could not install the missing packages")

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: gives_up)
    headers = sign_in("exits@example.com")
    job = wait_for(upload(headers).json()["id"], headers, seconds=3)
    assert (job["status"], "install" in job["error_message"]) == ("failed", False)


def test_pages_left_by_a_killed_server_are_removed(client, slow_scan, killed):
    start, release, _ = slow_scan
    work = settings.LOCAL_STORAGE_PATH / "work"
    start("killed@example.com")
    assert [f.name for f in work.glob("*/input.png")] == ["input.png"]
    with TestClient(app):
        assert [f.name for f in work.iterdir()] == ["server.lock"]


def test_a_second_server_leaves_a_running_scan_alone(client, slow_scan, wait_for):
    start, release, _ = slow_scan
    headers, job_id = start("second-server@example.com")
    with TestClient(app):
        assert len(list((settings.LOCAL_STORAGE_PATH / "work").glob("*/input.png"))) == 1
    release.set()
    assert wait_for(job_id, headers)["status"] == "completed"


@pytest.mark.parametrize("linked", [False, True])
def test_only_the_folders_of_scans_are_removed(tmp_path, monkeypatch, linked):
    own = tmp_path / "own"
    for name in ("score_job_a", "songs"):
        (own / name).mkdir(parents=True)
        (own / name / "file").touch()
    (own / "notes.txt").touch()
    work = own
    if linked:
        work = tmp_path / "work"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(own), str(work))
        else:
            work.symlink_to(own)
    monkeypatch.setattr(runner, "_inline_work", work)
    runner.remove_interrupted_work()
    left = {"notes.txt", "songs"} | ({"score_job_a"} if linked else set())
    assert {f.name for f in own.iterdir()} == left


def test_a_composer_cannot_break_the_score_file(client, sign_in, upload, wait_for, monkeypatch):
    async def read(**kwargs):
        return {"pdf_bytes": b"%PDF-", "xml_bytes": SCORE, "page_count": 1, "engine": "x"}

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: read)
    headers = sign_in("noncharacter@example.com")
    job = wait_for(upload(headers).json()["id"], headers)
    path = f"/api/v1/jobs/{job['id']}"
    assert client.patch(path, headers=headers, json={"composer": "A\uffff\ufffe\x01 & <B>"}).status_code == 200
    score = ET.fromstring(client.get(f"{path}/parts/concert/xml", headers=headers).content)
    assert score.findtext("identification/creator") == "A & <B>"
