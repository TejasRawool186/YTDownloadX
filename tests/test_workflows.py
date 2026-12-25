"""Phase 3 tests: SSE job events, Zip64 archive, QR shares, settings, diagnostics, and deletion."""

from __future__ import annotations

import io
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.media_core.config import Settings
from packages.worker.executor import process_one_job


def _make_clip(target: Path) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1:size=320x240:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    assert proc.returncode == 0
    return target


@pytest.fixture()
def completed_job(tmp_path: Path):
    media_root = tmp_path / "media_secret_dir"
    settings = Settings(
        media_root=media_root,
        database_url=f"sqlite:///{(tmp_path / 'v2_p3.db').as_posix()}",
        session_secret="super-secret-session-value",
        min_free_disk_bytes=1024,
        artifact_ttl_hours=48,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v2/auth/bootstrap", json={"username": "owner", "password": "strongpassword123"}
            ).status_code
            == 201
        )
        clip = _make_clip(tmp_path / "sample.mp4")
        data = clip.read_bytes()
        imp_id = client.post(
            "/api/v2/imports", json={"filename": "sample.mp4", "expected_bytes": len(data)}
        ).json()["id"]
        client.put(f"/api/v2/imports/{imp_id}/parts/0", content=data)
        client.post(f"/api/v2/imports/{imp_id}/complete")
        ana_id = client.post("/api/v2/analyses", json={"import_id": imp_id}).json()["id"]
        job_id = client.post(
            "/api/v2/jobs",
            json={
                "analysis_id": ana_id,
                "profile": {"mode": "original", "container": "mkv"},
                "item_ids": ["local_0"],
                "idempotency_key": "p3-job-1",
            },
        ).json()["job_id"]
        process_one_job(app.state.session_factory, app.state.settings, worker_id="p3-worker")
        art_id = client.get(f"/api/v2/jobs/{job_id}").json()["artifacts"][0]["id"]
        yield client, app, job_id, art_id


class TestPhase3Workflows:
    def test_sse_events_and_last_event_id(self, completed_job):
        client, _, job_id, _ = completed_job
        res = client.get(f"/api/v2/jobs/{job_id}/events?once=true")
        assert res.status_code == 200
        assert "event: snapshot" in res.text
        assert "event: artifact_ready" in res.text
        assert "event: terminal" in res.text

        # Resume after revision 2 should omit earlier events
        res2 = client.get(f"/api/v2/jobs/{job_id}/events?once=true", headers={"Last-Event-ID": "2"})
        assert res2.status_code == 200
        assert "id: 1\n" not in res2.text
        assert "event: terminal" in res2.text

    def test_zip64_stored_archive(self, completed_job):
        client, _, job_id, _ = completed_job
        res = client.get(f"/api/v2/jobs/{job_id}/archive")
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(res.content), "r") as zf:
            infos = zf.infolist()
            assert len(infos) == 1
            assert infos[0].compress_type == zipfile.ZIP_STORED
            assert infos[0].filename.endswith(".mkv")

    def test_qr_share_recipient_download_and_revoke(self, completed_job):
        client, app, _, art_id = completed_job
        share = client.post(f"/api/v2/artifacts/{art_id}/share")
        assert share.status_code == 201
        body = share.json()
        assert body["qr_data_url"].startswith("data:image/png;base64,")
        token_path = body["share_url"].split("/api/v2", 1)[1]

        # Recipient client with no auth cookies can download
        with TestClient(app) as anon:
            dl = anon.get(f"/api/v2{token_path}")
            assert dl.status_code == 200
            assert len(dl.content) > 0

        # Owner revokes share -> recipient gets 410 SHARE_EXPIRED
        assert client.delete(f"/api/v2/shares/{body['share_id']}").status_code == 204
        with TestClient(app) as anon:
            dl_after = anon.get(f"/api/v2{token_path}")
            assert dl_after.status_code == 410
            assert dl_after.json()["error_code"] == "SHARE_EXPIRED"

    def test_settings_cap_and_redacted_diagnostics(self, completed_job):
        client, _, _, _ = completed_job
        patched = client.patch(
            "/api/v2/settings",
            json={"default_video_profile": "original", "default_audio_mode": "flac", "retention_hours": 120},
        )
        assert patched.status_code == 200
        # Capped at server artifact_ttl_hours (48)
        assert patched.json()["retention_hours"] == 48

        diag = client.get("/api/v2/diagnostics")
        assert diag.status_code == 200
        text = diag.text
        assert "media_secret_dir" not in text
        assert "super-secret-session-value" not in text
        assert diag.json()["binaries"]["ffmpeg"]["available"] is True

    def test_delete_job_removes_artifact_file(self, completed_job):
        client, app, job_id, _ = completed_job
        artifacts_dir = app.state.settings.media_root / "artifacts"
        assert any(artifacts_dir.iterdir())
        assert client.delete(f"/api/v2/jobs/{job_id}").status_code == 204
        assert not any(artifacts_dir.iterdir())
