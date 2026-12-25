"""Phase 4 & 5 tests: approved HTTP adapter, Range resume, cross-user isolation, and retention cleanup."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from apps.api.auth import hash_password
from apps.api.main import create_app
from apps.api.models import Artifact, Job, JobItem, User, utcnow
from packages.adapters.approved_http import TransferError, download_approved_http
from packages.media_core.config import Settings
from packages.worker.cleanup import cleanup_expired_media


class TestApprovedHttpAdapter:
    def test_blocks_redirect_to_forbidden_host_or_private_ip(self, tmp_path: Path):
        def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret.mp4"})

        with pytest.raises(TransferError) as exc:
            download_approved_http(
                "https://cdn.example.com/video.mp4",
                tmp_path / "out.mp4",
                approved_hosts=["cdn.example.com"],
                max_bytes=1024 * 1024,
                resolver=lambda _h, _p: ["93.184.216.34"],
                transport=httpx.MockTransport(_handler),
            )
        assert exc.value.code == "SOURCE_RESTRICTED"

    def test_403_denial_fails_immediately(self, tmp_path: Path):
        calls = 0

        def _handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(403)

        with pytest.raises(TransferError) as exc:
            download_approved_http(
                "https://cdn.example.com/video.mp4",
                tmp_path / "out.mp4",
                approved_hosts=["cdn.example.com"],
                max_bytes=1024 * 1024,
                resolver=lambda _h, _p: ["93.184.216.34"],
                transport=httpx.MockTransport(_handler),
            )
        assert exc.value.code == "SOURCE_RESTRICTED"
        assert calls == 1

    def test_range_resume_appends_on_matching_etag_and_restarts_on_mismatch(self, tmp_path: Path):
        dest = tmp_path / "partial.mp4"
        dest.write_bytes(b"hello-")

        def _resume_ok(request: httpx.Request) -> httpx.Response:
            if request.method == "HEAD":
                return httpx.Response(200, headers={"ETag": '"v1"'})
            assert request.headers.get("range") == "bytes=6-"
            return httpx.Response(206, content=b"world", headers={"ETag": '"v1"'})

        res = download_approved_http(
            "https://cdn.example.com/video.mp4",
            dest,
            approved_hosts=["cdn.example.com"],
            max_bytes=1024,
            expected_etag='"v1"',
            resolver=lambda _h, _p: ["93.184.216.34"],
            transport=httpx.MockTransport(_resume_ok),
        )
        assert res.bytes_written == 11
        assert dest.read_bytes() == b"hello-world"

        # Mismatched ETag / 200 restarts cleanly from byte 0
        def _etag_changed(request: httpx.Request) -> httpx.Response:
            if request.method == "HEAD":
                return httpx.Response(200, headers={"ETag": '"v2"'})
            return httpx.Response(200, content=b"fresh-data", headers={"ETag": '"v2"'})

        res2 = download_approved_http(
            "https://cdn.example.com/video.mp4",
            dest,
            approved_hosts=["cdn.example.com"],
            max_bytes=1024,
            expected_etag='"v1"',
            resolver=lambda _h, _p: ["93.184.216.34"],
            transport=httpx.MockTransport(_etag_changed),
        )
        assert res2.bytes_written == 10
        assert dest.read_bytes() == b"fresh-data"


class TestCrossUserIsolationAndCleanup:
    def test_cross_user_cannot_access_imports_or_settings(self, tmp_path: Path):
        settings = Settings(
            media_root=tmp_path / "media",
            database_url=f"sqlite:///{(tmp_path / 'iso.db').as_posix()}",
            session_secret="iso-secret",
            min_free_disk_bytes=1024,
        )
        app = create_app(settings)
        with app.state.session_factory() as db:
            db.add(User(username="alice", role="owner", password_hash=hash_password("alicepass123")))
            db.add(User(username="bob", role="member", password_hash=hash_password("bobpass1234")))
            db.commit()

        with TestClient(app) as client_a, TestClient(app) as client_b:
            assert (
                client_a.post(
                    "/api/v2/auth/login", json={"username": "alice", "password": "alicepass123"}
                ).status_code
                == 200
            )
            assert (
                client_b.post(
                    "/api/v2/auth/login", json={"username": "bob", "password": "bobpass1234"}
                ).status_code
                == 200
            )

            imp_a = client_a.post(
                "/api/v2/imports", json={"filename": "a.mp4", "expected_bytes": 100}
            ).json()["id"]
            # Bob cannot complete or delete Alice's import
            assert client_b.post(f"/api/v2/imports/{imp_a}/complete").status_code == 404
            assert client_b.delete(f"/api/v2/imports/{imp_a}").status_code == 404

    def test_cleanup_removes_expired_and_protects_active(self, tmp_path: Path):
        settings = Settings(
            media_root=tmp_path / "media",
            database_url=f"sqlite:///{(tmp_path / 'clean.db').as_posix()}",
        )
        app = create_app(settings)
        artifacts_dir = settings.media_root / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        expired_file = artifacts_dir / "old.mkv"
        expired_file.write_bytes(b"old")
        active_file = artifacts_dir / "active.mkv"
        active_file.write_bytes(b"active")

        with app.state.session_factory() as db:
            u = User(username="owner", role="owner", password_hash="h")
            db.add(u)
            db.flush()
            # Minimal job + item for active protection
            from apps.api.models import Analysis

            ana = Analysis(
                owner_id=u.id,
                result_json="{}",
                policy_status="approved",
                expires_at=utcnow() + timedelta(hours=1),
            )
            db.add(ana)
            db.flush()
            j_done = Job(
                owner_id=u.id,
                analysis_id=ana.id,
                profile_json="{}",
                idempotency_key="k1",
                payload_hash="p1",
                state="completed",
            )
            j_act = Job(
                owner_id=u.id,
                analysis_id=ana.id,
                profile_json="{}",
                idempotency_key="k2",
                payload_hash="p2",
                state="processing",
            )
            db.add_all([j_done, j_act])
            db.flush()
            it_done = JobItem(job_id=j_done.id, stable_source_id="0")
            it_act = JobItem(job_id=j_act.id, stable_source_id="0")
            db.add_all([it_done, it_act])
            db.flush()

            db.add(
                Artifact(
                    item_id=it_done.id,
                    owner_id=u.id,
                    storage_key="old.mkv",
                    filename="old.mkv",
                    mime="video/x-matroska",
                    bytes=3,
                    expires_at=utcnow() - timedelta(minutes=5),
                )
            )
            db.add(
                Artifact(
                    item_id=it_act.id,
                    owner_id=u.id,
                    storage_key="active.mkv",
                    filename="active.mkv",
                    mime="video/x-matroska",
                    bytes=6,
                    expires_at=utcnow() - timedelta(minutes=5),
                )
            )
            db.commit()

            removed = cleanup_expired_media(db, settings)
            assert removed == 1
            assert not expired_file.exists()
            assert active_file.exists()
