"""Integration tests for the Flask API in app.py.

yt-dlp and the download executor are mocked so no network is needed.
"""

import concurrent.futures
from unittest import mock

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("YT_DOWNLOAD_ROOT", str(tmp_path))
    import importlib

    import app as app_module
    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True

    # Never run real downloads from the test suite
    class FakeExecutor:
        def submit(self, fn, *args, **kwargs):
            fut = concurrent.futures.Future()
            fut.set_result(None)
            return fut

    monkeypatch.setattr(app_module, "EXECUTOR", FakeExecutor())
    with app_module.app.test_client() as c:
        yield c, app_module


FAKE_VIDEO_INFO = {
    "id": "abc123",
    "title": "Test Video",
    "duration": 300,
    "uploader": "Test Channel",
    "thumbnail": "https://example.com/t.jpg",
    "formats": [
        {"vcodec": "none", "height": None},
        {"vcodec": "avc1", "height": 1080},
        {"vcodec": "avc1", "height": 720},
    ],
}


class FakeYDL:
    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return FAKE_VIDEO_INFO

    def download(self, urls):
        return 0


class TestPages:
    def test_index(self, client):
        c, _ = client
        r = c.get("/")
        assert r.status_code == 200
        assert b"<html" in r.data.lower() or r.data

    def test_about(self, client):
        c, _ = client
        r = c.get("/about")
        assert r.status_code == 200

    def test_contact(self, client):
        c, _ = client
        r = c.get("/contact")
        assert r.status_code == 200

    def test_health(self, client):
        c, _ = client
        r = c.get("/api/health")
        assert r.status_code == 200
        body = r.get_json()
        assert body["status"] == "ok"


class TestMetadata:
    def test_requires_json_body(self, client):
        c, _ = client
        r = c.post("/api/metadata", data="not json", content_type="text/plain")
        assert r.status_code == 400

    def test_requires_valid_url(self, client):
        c, _ = client
        for bad in (None, "", "javascript:alert(1)", "ftp://x", "not-a-url"):
            r = c.post("/api/metadata", json={"url": bad})
            assert r.status_code == 400, bad
            assert "error" in r.get_json()

    def test_returns_video_metadata(self, client):
        c, m = client
        with mock.patch.object(m.yt_dlp, "YoutubeDL", FakeYDL):
            r = c.post("/api/metadata", json={"url": "https://youtu.be/abc123"})
        assert r.status_code == 200
        body = r.get_json()
        assert body["type"] == "video"
        assert body["video"]["title"] == "Test Video"
        assert "1080p" in body["video"]["resolutions"]
        assert "720p" in body["video"]["resolutions"]

    def test_extractor_failure_is_user_friendly(self, client):
        c, m = client

        class BrokenYDL(FakeYDL):
            def extract_info(self, url, download=False):
                raise RuntimeError("Sign in to confirm you're not a bot")

        with mock.patch.object(m.yt_dlp, "YoutubeDL", BrokenYDL):
            r = c.post("/api/metadata", json={"url": "https://youtu.be/abc123"})
        assert r.status_code == 400
        assert "error" in r.get_json()


class TestDownload:
    def test_requires_valid_url(self, client):
        c, _ = client
        r = c.post("/api/download", json={"url": ""})
        assert r.status_code == 400

    def test_rejects_non_object_body(self, client):
        c, _ = client
        r = c.post("/api/download", data="[1,2,3]", content_type="application/json")
        assert r.status_code == 400

    def test_queues_job(self, client):
        c, m = client
        r = c.post(
            "/api/download",
            json={"url": "https://youtu.be/abc123", "kind": "mp3", "resolution": "best"},
        )
        assert r.status_code == 202
        job_id = r.get_json()["job_id"]
        with m.jobs_lock:
            job = m.jobs[job_id]
        assert job["status"] == "queued"
        assert job["kind"] == "mp3"

    def test_invalid_kind_falls_back_to_mp4(self, client):
        c, m = client
        r = c.post("/api/download", json={"url": "https://youtu.be/abc123", "kind": "exe"})
        job_id = r.get_json()["job_id"]
        with m.jobs_lock:
            assert m.jobs[job_id]["kind"] == "mp4"


class TestProgress:
    def test_unknown_job_404(self, client):
        c, _ = client
        assert c.get("/api/progress/does-not-exist").status_code == 404

    def test_status_alias(self, client):
        c, _ = client
        assert c.get("/api/status/does-not-exist").status_code == 404

    def test_reports_job_state(self, client):
        c, m = client
        with m.jobs_lock:
            m.jobs["job-1"] = {
                "id": "job-1",
                "status": "completed",
                "progress": 100,
                "filename": "x.mp4",
                "items": {},
            }
        r = c.get("/api/progress/job-1")
        assert r.status_code == 200
        body = r.get_json()
        assert body["status"] == "completed"
        assert body["progress"] == 100

    def test_error_jobs_report_error(self, client):
        c, m = client
        with m.jobs_lock:
            m.jobs["job-2"] = {"id": "job-2", "status": "error", "error": "boom", "items": {}}
        body = c.get("/api/progress/job-2").get_json()
        assert body["error"] == "boom"


class TestFileDownload:
    def test_unknown_job_dir_404(self, client):
        c, _ = client
        assert c.get("/download/nope/file.mp4").status_code == 404

    def test_directory_traversal_blocked(self, client, tmp_path):
        c, m = client
        job_dir = tmp_path / "job-3"
        job_dir.mkdir()
        (job_dir / "real.mp4").write_bytes(b"x")
        r = c.get("/download/job-3/..%5C..%5C..%5Cwindows%5Cwin.ini")
        assert r.status_code in (400, 404)

    def test_serves_real_file(self, client, tmp_path):
        c, m = client
        job_dir = tmp_path / "job-4"
        job_dir.mkdir()
        (job_dir / "video.mp4").write_bytes(b"fake video bytes")
        r = c.get("/download/job-4/video.mp4")
        assert r.status_code == 200
        assert r.data == b"fake video bytes"

    def test_missing_file_404(self, client, tmp_path):
        c, m = client
        (tmp_path / "job-5").mkdir()
        assert c.get("/download/job-5/nothing.mp4").status_code == 404


class TestQrAndHelpers:
    def test_qr_code_data_url(self, client):
        c, m = client
        out = m.generate_qr_code("https://example.com/dl")
        assert out is not None
        assert out.startswith("data:image/png;base64,")

    def test_format_selector_delegation(self, client):
        _, m = client
        assert m.get_format_selector("mp3", None).startswith("bestaudio")
        assert "height<=720" in m.get_format_selector("mp4", "720")
