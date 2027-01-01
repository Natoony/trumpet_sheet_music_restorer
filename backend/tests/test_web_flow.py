"""The path a user takes: sign in, upload, watch progress, download."""

import asyncio
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from starlette.websockets import WebSocketDisconnect

from app.pipelines import CannotRead
from app.utils.storage import get_storage
from app.workers import runner
from tests.conftest import PASSWORD

SCORE = (
    b"<score-partwise><part-list><score-part id='P1'/></part-list><part id='P1'><measure number='1'><attributes>"
    b"<key><fifths>-2</fifths></key><clef><sign>G</sign><line>2</line></clef></attributes>"
    b"<note><pitch><step>B</step><alter>-1</alter><octave>4</octave></pitch><duration>4</duration></note>"
    b"</measure></part></score-partwise>"
)


@pytest.fixture
def fake_pipeline(monkeypatch):
    """Stands in for the slow recognition step."""

    async def run(input_path, work_dir, options, progress_callback):
        assert input_path.read_bytes()
        await progress_callback("omr", 40, "[omr] Reading page 1")
        await progress_callback("engrave", 90, "[engrave] Engraving")
        return {"pdf_bytes": b"%PDF-1.4 test", "xml_bytes": SCORE, "page_count": 1, "engine": "stub"}

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: run)


def test_login_returns_no_refresh_token_to_browsers(client, sign_in):
    sign_in("cookie@example.com")
    body = client.post(
        "/api/v1/auth/login", json={"email": "cookie@example.com", "password": PASSWORD}
    ).json()
    assert body["refresh_token"] is None
    assert client.cookies.get("refresh_token")


def test_refresh_uses_the_cookie_and_rotates_it(client, sign_in):
    sign_in("rotate@example.com")
    old = client.cookies.get("refresh_token")
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200, response.text
    assert client.cookies.get("refresh_token") != old


def test_a_cookie_token_is_never_returned_in_the_body(client, sign_in):
    sign_in("claims-native@example.com")
    response = client.post("/api/v1/auth/refresh", headers={"X-Client-Platform": "native"})
    assert response.status_code == 200
    assert response.json()["refresh_token"] is None


def test_native_app_gets_and_sends_the_refresh_token_itself(client, sign_in):
    sign_in("native@example.com")
    client.cookies.clear()
    native = {"X-Client-Platform": "native"}
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "native@example.com", "password": PASSWORD},
        headers=native,
    )
    token = login.json()["refresh_token"]
    client.cookies.clear()
    refreshed = client.post(
        "/api/v1/auth/refresh", headers={**native, "Authorization": f"Bearer {token}"}
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["refresh_token"]


def test_logout_revokes_the_refresh_token(client, sign_in):
    headers = sign_in("logout@example.com")
    token = client.cookies.get("refresh_token")
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    again = client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {token}"})
    assert again.status_code == 401


def test_image_job_runs_and_downloads(client, sign_in, upload, wait_for, fake_pipeline):
    headers = sign_in("scan@example.com")
    created = upload(headers, name="Morning Exercise.png")
    assert created.status_code == 201, created.text

    job = wait_for(created.json()["id"], headers)
    assert job["status"] == "completed", job
    assert "[omr] Reading page 1" in job["logs"]
    assert "[engrave] Engraving" in job["logs"]
    assert job["steps_completed"] == ["queued", "omr", "engrave", "completed"]
    assert datetime.fromisoformat(job["created_at"]).tzinfo is not None

    pdf = client.get(f"/api/v1/jobs/{job['id']}/parts/concert/pdf", headers=headers)
    assert pdf.content == b"%PDF-1.4 test"
    assert pdf.headers["content-type"] == "application/pdf"


def test_a_finished_score_is_written_out_for_any_instrument(client, sign_in, upload, wait_for, fake_pipeline, monkeypatch):
    engraved = []
    monkeypatch.setattr("app.api.v1.jobs.engrave", lambda xml: engraved.append(xml) or b"%PDF-1.4 part")
    headers = sign_in("parts@example.com")
    part = f"/api/v1/jobs/{wait_for(upload(headers).json()['id'], headers)['id']}/parts"

    xml = client.get(f"{part}/trumpet/xml", headers=headers)
    assert b"<step>C</step><octave>5</octave>" in xml.content
    assert client.get(f"{part}/trumpet/pdf", headers=headers).content == b"%PDF-1.4 part"
    assert engraved == [xml.content]
    assert client.get(f"{part}/tuba", headers=headers).json() == {"out_of_range": [], "to_check": []}
    assert client.get(f"{part}/double-bass", headers=headers).json()["out_of_range"] == [{"bar": "1", "note": "B♭5"}]

    assert client.get(f"{part}/kazoo/pdf", headers=headers).status_code == 404
    for path in ("trumpet", "trumpet/xml", "trumpet/pdf"):
        assert client.get(f"{part}/{path}", headers=sign_in("nosy@example.com")).status_code == 404
        client.cookies.clear()
        assert client.get(f"{part}/{path}").status_code in (401, 403)


def test_a_score_saved_as_a_trumpet_part_gets_a_new_pdf(client, sign_in, upload, wait_for, fake_pipeline, monkeypatch):
    saved = (Path(__file__).parent / "data" / "saved_trumpet_part.musicxml").read_bytes()
    monkeypatch.setattr("app.api.v1.jobs.engrave", lambda xml: b"%PDF-1.4 concert")
    headers = sign_in("earlier@example.com")
    job_id = wait_for(upload(headers).json()["id"], headers)["id"]
    asyncio.run(get_storage().put(f"outputs/{job_id}/score.musicxml", saved, ""))
    assert client.get(f"/api/v1/jobs/{job_id}/parts/concert/pdf", headers=headers).content == b"%PDF-1.4 concert"


def test_an_unknown_instrument_is_refused(sign_in, upload):
    assert upload(sign_in("kazoo@example.com"), options='{"written_for": "kazoo"}').status_code == 422


def test_uploaded_filename_cannot_leave_the_work_folder(client, sign_in, upload, wait_for, fake_pipeline):
    headers = sign_in("path@example.com")
    created = upload(headers, name="..\\..\\evil.png")
    assert created.json()["original_filename"] == "evil.png"
    assert wait_for(created.json()["id"], headers)["status"] == "completed"


@pytest.mark.parametrize("error, shown", [
    (CannotRead("No notes were found."), "No notes were found."),
    (RuntimeError("/srv/app failed"), "Something went wrong while reading this file. Please try again."),
])
def test_failed_job_reports_the_reason(client, sign_in, upload, wait_for, monkeypatch, error, shown):
    async def broken(**kwargs):
        raise error

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: broken)
    headers = sign_in("fail@example.com")
    job = wait_for(upload(headers).json()["id"], headers)
    assert (job["status"], job["error_message"]) == ("failed", shown)


def test_cancelled_job_stays_cancelled(client, sign_in, upload, wait_for, monkeypatch):
    started, release = threading.Event(), threading.Event()

    async def slow(input_path, work_dir, options, progress_callback):
        started.set()
        release.wait(5)
        await progress_callback("omr", 50, "[omr]")
        raise AssertionError("ran on after being cancelled")

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: slow)
    headers = sign_in("cancel@example.com")
    job_id = upload(headers).json()["id"]
    assert started.wait(5)
    assert client.post(f"/api/v1/jobs/{job_id}/cancel", headers=headers).status_code == 200
    release.set()
    runner.wait_until_idle()
    assert wait_for(job_id, headers)["status"] == "cancelled"


def test_deleting_a_running_job_stops_it(client, sign_in, upload, monkeypatch):
    started, release, ran_on = threading.Event(), threading.Event(), []

    async def slow(input_path, work_dir, options, progress_callback):
        started.set()
        release.wait(5)
        await progress_callback("omr", 50, "[omr]")
        ran_on.append(True)

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: slow)
    headers = sign_in("delete@example.com")
    job_id = upload(headers).json()["id"]
    assert started.wait(5)
    assert client.delete(f"/api/v1/jobs/{job_id}", headers=headers).status_code == 200
    release.set()
    runner.wait_until_idle()
    assert not ran_on
    assert client.get(f"/api/v1/jobs/{job_id}", headers=headers).status_code == 404


def test_files_saved_while_a_job_is_deleted_are_removed(client, sign_in, upload, fake_pipeline, monkeypatch):
    saved, release = threading.Event(), threading.Event()
    storage, put = get_storage(), get_storage().put

    async def slow_put(key, data, content_type):
        await put(key, data, content_type)
        if key.endswith(".musicxml"):
            saved.set()
            release.wait(5)

    headers = sign_in("race@example.com")
    monkeypatch.setattr(storage, "put", slow_put)
    job_id = upload(headers).json()["id"]
    assert saved.wait(5)
    assert client.delete(f"/api/v1/jobs/{job_id}", headers=headers).status_code == 200
    release.set()
    runner.wait_until_idle()
    assert not (storage.base_path / "outputs" / job_id).exists()


def test_a_job_deleted_just_before_its_last_save_leaves_no_files(client, sign_in, upload, fake_pipeline, monkeypatch):
    headers = sign_in("last@example.com")
    deleted = []

    class Clock:
        """Deletes the job at the last thing it does before its final save."""

        @staticmethod
        def monotonic():
            if deleted:
                assert client.delete(f"/api/v1/jobs/{deleted[0]}", headers=headers).status_code == 200
            return 0.0

    monkeypatch.setattr("app.api.v1.jobs.dispatch", lambda job: None)
    job_id = upload(headers).json()["id"]
    monkeypatch.setattr(runner, "time", Clock)
    put = get_storage().put

    async def last_put(key, data, content_type):
        await put(key, data, content_type)
        if key.endswith(".musicxml"):
            deleted.append(job_id)

    monkeypatch.setattr(get_storage(), "put", last_put)
    assert asyncio.run(runner._run_job(job_id))["status"] == "cancelled"
    assert not (get_storage().base_path / "outputs" / job_id).exists()


def test_a_token_from_before_the_account_existed_is_refused(client, sign_in):
    from sqlalchemy import update

    from app.models.user import User

    async def recreate():
        async with runner.worker_session() as db:
            later = datetime.now(timezone.utc) + timedelta(hours=1)
            await db.execute(update(User).where(User.email == "reused@example.com").values(created_at=later))
            await db.commit()

    headers = sign_in("reused@example.com")
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    asyncio.run(recreate())
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_a_restart_fails_unfinished_jobs(client, sign_in, upload, monkeypatch):
    monkeypatch.setattr("app.api.v1.jobs.dispatch", lambda job: None)
    headers = sign_in("restart@example.com")
    job_id = upload(headers).json()["id"]
    asyncio.run(runner.fail_interrupted_jobs())
    job = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert job["status"] == "failed"
    assert "restarted" in job["error_message"]


def test_celery_gets_the_registered_task_and_the_job_id(monkeypatch, client, sign_in, upload):
    from app.config import settings
    from app.workers.celery_app import celery_app

    sent = []
    monkeypatch.setattr(settings, "JOB_RUNNER", "celery")
    monkeypatch.setattr(celery_app, "send_task", lambda name, **kw: sent.append((name, kw)))
    headers = sign_in("celery@example.com")
    job_id = upload(headers).json()["id"]
    assert sent == [("app.workers.image_tasks.process_image_job", {"args": [job_id], "task_id": job_id})]
    celery_app.loader.import_default_modules()
    assert sent[0][0] in celery_app.tasks


def test_hybrid_jobs_are_refused(sign_in, upload):
    response = upload(sign_in("hybrid@example.com"), "hybrid", "a.zip", "application/zip", b"PK\x03\x04")
    assert response.status_code == 400


def test_bad_options_are_refused(sign_in, upload):
    assert upload(sign_in("options@example.com"), options='{"dpi": 99999}').status_code == 422


def test_progress_socket_needs_the_owner(client, sign_in, upload, wait_for, fake_pipeline):
    owner, stranger = sign_in("owner@example.com"), sign_in("stranger@example.com")
    job_id = upload(owner).json()["id"]
    wait_for(job_id, owner)

    def first_message(headers):
        with client.websocket_connect(f"/api/v1/jobs/{job_id}/ws") as ws:
            ws.send_json({"token": headers["Authorization"].removeprefix("Bearer ")})
            return ws.receive_json()

    assert first_message(owner)["status"] == "completed"
    for headers in (stranger, {"Authorization": "Bearer nope"}):
        with pytest.raises(WebSocketDisconnect) as closed:
            first_message(headers)
        assert closed.value.code == 1008


def test_jobs_can_be_searched_and_deleted(client, sign_in, upload, wait_for, fake_pipeline):
    headers = sign_in("library@example.com")
    job = wait_for(upload(headers, options='{"title": "Haydn 100%"}').json()["id"], headers)
    search = lambda text: client.get("/api/v1/jobs", params={"search": text}, headers=headers).json()
    assert [j["title"] for j in search("haydn 100%")["items"]] == ["Haydn 100%"]
    assert search("%x")["total"] == 0

    assert client.delete(f"/api/v1/jobs/{job['id']}", headers=sign_in("other@example.com")).status_code == 404
    assert client.delete(f"/api/v1/jobs/{job['id']}", headers=headers).status_code == 200
    assert search("haydn")["total"] == 0
    assert not (get_storage().base_path / "outputs" / job["id"]).exists()


def test_deleting_an_account_removes_its_files(client, sign_in, upload, wait_for, fake_pipeline):
    headers = sign_in("leaving@example.com")
    client.post("/api/v1/auth/api-keys", headers=headers, json={"name": "ci"})
    job = wait_for(upload(headers).json()["id"], headers)
    assert client.delete("/api/v1/users/me", headers=headers).status_code == 200
    assert not (get_storage().base_path / "outputs" / job["id"]).exists()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_api_key_can_expire(client, sign_in):
    created = client.post(
        "/api/v1/auth/api-keys", headers=sign_in("keys@example.com"), json={"name": "ci", "expires_in_days": 7}
    )
    assert created.status_code == 201, created.text


def test_only_paid_tiers_can_cancel_a_subscription(client, sign_in):
    from app.api.deps import get_current_user, require_pro
    from app.models.user import SubscriptionTier, User

    headers = sign_in("tier@example.com")
    assert client.post("/api/v1/users/me/subscription/cancel", headers=headers).status_code == 403
    pro = User(id=1, tier=SubscriptionTier.PRO)
    assert require_pro(pro) is pro


def test_email_features_say_they_are_unavailable(client):
    response = client.post("/api/v1/auth/forgot-password", json={"email": "a@example.com"})
    assert response.status_code == 501


def test_large_uploads_are_refused_cleanly(client):
    response = client.post("/api/v1/auth/login", headers={"Content-Length": str(10**10)}, content=b"{}")
    assert response.status_code == 413


def test_only_the_owner_can_change_the_composer(client, sign_in, upload, wait_for, fake_pipeline):
    headers = sign_in("composer@example.com")
    job = f"/api/v1/jobs/{upload(headers).json()['id']}"
    wait_for(job.rsplit("/", 1)[1], headers)
    assert client.patch(job, headers=sign_in("other@example.com"), json={"composer": "X"}).status_code == 404
    assert client.patch(job, headers=headers, json={"composer": " B. Writer "}).json()["options"]["composer"] == "B. Writer"
    assert b"B. Writer" in client.get(f"{job}/parts/concert/xml", headers=headers).content


@pytest.mark.parametrize("typed, kept", [(None, "C. Printed"), ("B. Writer", "B. Writer")])
def test_the_printed_composer_is_kept_unless_one_was_typed(client, sign_in, upload, wait_for, monkeypatch, typed, kept):
    printed = b"<identification><creator type='composer'>C. Printed</creator></identification>"

    async def reads_a_name(**kwargs):
        xml = SCORE.replace(b"<part-list>", printed + b"<part-list>")
        return {"pdf_bytes": b"%PDF-", "xml_bytes": xml, "page_count": 1, "engine": "fake"}

    monkeypatch.setattr(runner, "load_pipeline", lambda job_type: reads_a_name)
    headers = sign_in(f"printed-{bool(typed)}@example.com")
    job = wait_for(upload(headers, options=json.dumps({"composer": typed})).json()["id"], headers)
    assert job["options"]["composer"] == kept
    xml = client.get(f"/api/v1/jobs/{job['id']}/parts/concert/xml", headers=headers).text
    assert f">{kept}</creator>" in xml
