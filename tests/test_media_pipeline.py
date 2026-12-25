"""Phase 2 real-media integration tests (FFprobe, planner, worker, analyses/jobs/artifacts)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.media_core.config import Settings
from packages.media_core.ffprobe import probe_media_file
from packages.media_core.planner import JobProfile, build_execution_plan
from packages.worker.executor import process_one_job


def _make_test_mp4(target: Path, width: int = 1280, height: int = 720, duration: float = 1.0) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg must be installed for Phase 2 real-media tests"
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration={duration}:size={width}x{height}:rate=30",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration}",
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
    assert proc.returncode == 0, f"ffmpeg fixture generation failed: {proc.stderr}"
    return target


@pytest.fixture()
def authed_client(tmp_path: Path):
    settings = Settings(
        media_root=tmp_path / "media",
        database_url=f"sqlite:///{(tmp_path / 'v2.db').as_posix()}",
        session_secret="phase2-secret",
        min_free_disk_bytes=1024,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        res = client.post(
            "/api/v2/auth/bootstrap", json={"username": "owner", "password": "strongpassword123"}
        )
        assert res.status_code == 201
        yield client, app


class TestFFprobeAndPlanner:
    def test_probe_reports_truthful_profiles(self, tmp_path: Path):
        clip = _make_test_mp4(tmp_path / "clip720.mp4", width=1280, height=720)
        snap = probe_media_file(clip)
        profile_ids = {p.id for p in snap.supported_video_profiles}
        assert "original" in profile_ids
        assert "720p" in profile_ids
        assert "480p" in profile_ids
        assert "1080p" not in profile_ids
        assert "2160p" not in profile_ids
        assert "4320p" not in profile_ids

        # Upscaling rejected by planner
        with pytest.raises(ValueError, match="UNSUPPORTED_PROFILE"):
            build_execution_plan(snap, JobProfile(mode="1080p"), clip, tmp_path / "out")

    def test_original_uses_streamcopy_remux(self, tmp_path: Path):
        clip = _make_test_mp4(tmp_path / "clip.mp4", width=640, height=360)
        snap = probe_media_file(clip)
        plan = build_execution_plan(
            snap, JobProfile(mode="original", container="mkv"), clip, tmp_path / "out"
        )
        assert plan.strategy == "remux"
        assert plan.output_ext == ".mkv"
        assert "-c" in plan.ffmpeg_args and "copy" in plan.ffmpeg_args


class TestEndToEndMediaPipeline:
    def test_import_analyze_remux_and_range_download(self, authed_client, tmp_path: Path):
        client, app = authed_client
        clip = _make_test_mp4(tmp_path / "source.mp4", width=640, height=360)
        data = clip.read_bytes()

        # 1. Import
        imp = client.post("/api/v2/imports", json={"filename": "source.mp4", "expected_bytes": len(data)})
        assert imp.status_code == 201
        imp_id = imp.json()["id"]
        assert client.put(f"/api/v2/imports/{imp_id}/parts/0", content=data).status_code == 200
        assert client.post(f"/api/v2/imports/{imp_id}/complete").status_code == 200

        # 2. Analyze
        ana = client.post("/api/v2/analyses", json={"import_id": imp_id})
        assert ana.status_code == 201
        ana_id = ana.json()["id"]
        assert ana.json()["policy_status"] == "approved"
        assert any(t["type"] == "video" and t["height"] == 360 for t in ana.json()["snapshot"]["tracks"])

        # 3. Create job + test idempotency
        job_req = {
            "analysis_id": ana_id,
            "profile": {"mode": "original", "container": "mkv"},
            "item_ids": ["local_0"],
            "idempotency_key": "idem-remux-1",
        }
        job1 = client.post("/api/v2/jobs", json=job_req)
        assert job1.status_code == 202
        job_id = job1.json()["job_id"]

        # Same key + same payload returns original job
        job_dup = client.post("/api/v2/jobs", json=job_req)
        assert job_dup.status_code == 202
        assert job_dup.json()["job_id"] == job_id

        # Same key + different payload returns 409
        job_conflict = client.post(
            "/api/v2/jobs",
            json={**job_req, "profile": {"mode": "audio_only", "audio": "mp3_320"}},
        )
        assert job_conflict.status_code == 409

        # 4. Run worker
        processed_id = process_one_job(app.state.session_factory, app.state.settings, worker_id="test-w1")
        assert processed_id == job_id

        job_done = client.get(f"/api/v2/jobs/{job_id}")
        assert job_done.status_code == 200
        assert job_done.json()["state"] == "completed"
        artifacts = job_done.json()["artifacts"]
        assert len(artifacts) == 1
        art_id = artifacts[0]["id"]
        assert artifacts[0]["filename"].endswith(".mkv")

        # 5. Range download (206) and invalid range (416)
        partial = client.get(f"/api/v2/artifacts/{art_id}/content", headers={"Range": "bytes=0-15"})
        assert partial.status_code == 206
        assert len(partial.content) == 16

        bad_range = client.get(
            f"/api/v2/artifacts/{art_id}/content", headers={"Range": "bytes=99999999-100000000"}
        )
        assert bad_range.status_code == 416

    def test_audio_extraction_mp3_and_flac(self, authed_client, tmp_path: Path):
        client, app = authed_client
        clip = _make_test_mp4(tmp_path / "audio_src.mp4", width=320, height=240)
        data = clip.read_bytes()

        imp_id = client.post(
            "/api/v2/imports", json={"filename": "audio_src.mp4", "expected_bytes": len(data)}
        ).json()["id"]
        client.put(f"/api/v2/imports/{imp_id}/parts/0", content=data)
        client.post(f"/api/v2/imports/{imp_id}/complete")
        ana_id = client.post("/api/v2/analyses", json={"import_id": imp_id}).json()["id"]

        for mode, ext in (("mp3_320", ".mp3"), ("flac", ".flac")):
            res = client.post(
                "/api/v2/jobs",
                json={
                    "analysis_id": ana_id,
                    "profile": {"mode": "audio_only", "audio": mode},
                    "item_ids": ["local_0"],
                    "idempotency_key": f"idem-{mode}",
                },
            )
            assert res.status_code == 202
            job_id = res.json()["job_id"]
            process_one_job(app.state.session_factory, app.state.settings, worker_id="test-w1")
            done = client.get(f"/api/v2/jobs/{job_id}").json()
            assert done["state"] == "completed"
            assert done["artifacts"][0]["filename"].endswith(ext)

    def test_policy_denies_unapproved_remote_url(self, authed_client):
        client, _ = authed_client
        res = client.post("/api/v2/analyses", json={"source_url": "https://unapproved.example.com/video.mp4"})
        assert res.status_code == 403
        assert res.json()["error_code"] == "SOURCE_RESTRICTED"
