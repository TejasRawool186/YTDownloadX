"""Tests for YouTube yt-dlp metadata, format selection, and API integration (mocked yt-dlp)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.adapters import youtube_ytdlp
from packages.media_core.config import Settings
from packages.media_core.planner import JobProfile


class TestYouTubeUrlValidation:
    def test_accepts_youtube_domains(self):
        assert youtube_ytdlp.is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is True
        assert youtube_ytdlp.is_youtube_url("https://youtu.be/dQw4w9WgXcQ") is True
        assert youtube_ytdlp.is_youtube_url("https://music.youtube.com/watch?v=abc123") is True

    def test_rejects_non_youtube_or_credentials(self):
        assert youtube_ytdlp.is_youtube_url("https://evil.com/watch?v=123") is False
        assert youtube_ytdlp.is_youtube_url("https://user:pass@youtube.com/watch?v=123") is False
        assert youtube_ytdlp.is_youtube_url("ftp://youtube.com/watch?v=123") is False


class TestYouTubeFormatBuilder:
    def test_video_resolution_selector_and_audio_postprocessors(self):
        fmt, merge_fmt, pp = youtube_ytdlp._build_ytdlp_format(JobProfile(mode="2160p"))
        assert fmt == "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best"
        assert merge_fmt == "mp4"
        assert pp == []

        afmt, amerge, app = youtube_ytdlp._build_ytdlp_format(JobProfile(mode="audio_only", audio="mp3_320"))
        assert afmt == "bestaudio/best"
        assert amerge is None
        assert app[0]["preferredcodec"] == "mp3"
        assert app[0]["preferredquality"] == "320"


class TestYouTubeAnalysisApi:
    def test_analyze_youtube_video_and_playlist(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        class _FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def extract_info(self, url, download=False):
                if "list=" in url:
                    return {
                        "_type": "playlist",
                        "title": "Sample Playlist",
                        "entries": [
                            {"id": "v1", "title": "First", "duration": 60, "uploader": "Ch1"},
                            {"id": "v2", "title": "Second", "duration": 120, "uploader": "Ch2"},
                        ],
                    }
                return {
                    "id": "vid123",
                    "title": "Sample 4K Video",
                    "duration": 95,
                    "uploader": "Creator",
                    "thumbnail": "https://i.ytimg.com/vi/vid123/hqdefault.jpg",
                    "webpage_url": url,
                    "formats": [
                        {"vcodec": "avc1", "height": 1080},
                        {"vcodec": "vp9", "height": 2160},
                    ],
                }

        monkeypatch.setattr(youtube_ytdlp.yt_dlp, "YoutubeDL", _FakeYDL)

        settings = Settings(
            media_root=tmp_path / "media",
            database_url=f"sqlite:///{(tmp_path / 'yt.db').as_posix()}",
            session_secret="yt-test-secret",
            min_free_disk_bytes=1024,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            client.post("/api/v2/auth/bootstrap", json={"username": "owner", "password": "strongpassword123"})

            # Single video
            res = client.post(
                "/api/v2/analyses", json={"source_url": "https://www.youtube.com/watch?v=vid123"}
            )
            assert res.status_code == 201
            body = res.json()
            assert body["youtube"]["type"] == "video"
            assert body["youtube"]["video"]["resolutions"] == ["2160p", "1080p"]

            # Playlist
            pl = client.post(
                "/api/v2/analyses", json={"source_url": "https://www.youtube.com/playlist?list=PL123"}
            )
            assert pl.status_code == 201
            assert pl.json()["youtube"]["type"] == "playlist"
            assert len(pl.json()["youtube"]["entries"]) == 2
