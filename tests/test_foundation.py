"""Phase 1 unit and integration tests for YTDownloadX V2 foundation."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.db import Base, create_db_engine, create_session_factory
from apps.api.main import create_app
from apps.api.models import Analysis, Job, User, utcnow
from packages.media_core.config import Settings
from packages.media_core.paths import ensure_contained_path, sanitize_filename
from packages.media_core.source_policy import SourcePolicyError, validate_approved_url
from packages.worker.lease import claim_next_job, renew_lease


@pytest.fixture()
def v2_client(tmp_path: Path):
    media_root = tmp_path / "media"
    settings = Settings(
        app_mode="hosted_auth",
        media_root=media_root,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        session_secret="test-secret-key",
        min_free_disk_bytes=1024,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client, app


class TestSourcePolicy:
    def test_fails_closed_when_allowlist_empty(self):
        with pytest.raises(SourcePolicyError) as exc:
            validate_approved_url("https://example.com/video.mp4", [])
        assert exc.value.code == "SOURCE_RESTRICTED"

    def test_blocks_private_and_loopback_ips(self):
        for ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
            with pytest.raises(SourcePolicyError) as exc:
                validate_approved_url(
                    "https://media.example.com/clip.mp4",
                    ["media.example.com"],
                    resolver=lambda _h, _p, addr=ip: [addr],
                )
            assert exc.value.code == "SOURCE_RESTRICTED"

    def test_rejects_credentials_and_non_standard_ports(self):
        with pytest.raises(SourcePolicyError):
            validate_approved_url("https://user:pass@media.example.com/clip.mp4", ["media.example.com"])
        with pytest.raises(SourcePolicyError):
            validate_approved_url("https://media.example.com:8443/clip.mp4", ["media.example.com"])

    def test_accepts_allowlisted_public_ip(self):
        decision = validate_approved_url(
            "https://media.example.com/clip.mp4",
            ["media.example.com"],
            resolver=lambda _h, _p: ["93.184.216.34"],
        )
        assert decision.host == "media.example.com"
        assert decision.port == 443
        assert decision.resolved_ips == ("93.184.216.34",)


class TestPaths:
    def test_sanitize_filename_strips_separators(self):
        assert sanitize_filename("../../evil<file>.mp4") == "evil_file_.mp4"
        assert sanitize_filename("...") == "media"

    def test_ensure_contained_path_blocks_traversal(self, tmp_path: Path):
        with pytest.raises(ValueError):
            ensure_contained_path(tmp_path, "..", "outside.txt")


class TestAuthHealthAndImports:
    def test_liveness_and_readiness(self, v2_client):
        client, _ = v2_client
        live = client.get("/api/v2/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}

        ready = client.get("/api/v2/health/ready")
        assert ready.status_code in (200, 503)
        assert "checks" in ready.json()
        assert ready.json()["checks"]["database"] == "ok"
        assert ready.json()["checks"]["storage"] == "ok"

    def test_bootstrap_login_and_chunked_import(self, v2_client):
        client, _ = v2_client

        # Unauthenticated requests fail closed
        assert client.get("/api/v2/capabilities").status_code == 401

        # Bootstrap initial owner
        boot = client.post(
            "/api/v2/auth/bootstrap", json={"username": "owner", "password": "strongpassword123"}
        )
        assert boot.status_code == 201
        assert boot.json()["role"] == "owner"

        # Second bootstrap rejected
        boot2 = client.post(
            "/api/v2/auth/bootstrap", json={"username": "other", "password": "strongpassword123"}
        )
        assert boot2.status_code == 409

        # Capabilities accessible once authenticated
        caps = client.get("/api/v2/capabilities")
        assert caps.status_code == 200
        assert "4320p" in caps.json()["video_profiles"]
        assert "flac" in caps.json()["audio_modes"]

        # Chunked import lifecycle
        payload = b"fake-mp4-header-and-body"
        checksum = hashlib.sha256(payload).hexdigest()
        imp = client.post(
            "/api/v2/imports",
            json={"filename": "sample.mp4", "expected_bytes": len(payload), "checksum": checksum},
        )
        assert imp.status_code == 201
        imp_id = imp.json()["id"]

        part0 = client.put(f"/api/v2/imports/{imp_id}/parts/0", content=payload[:10])
        assert part0.status_code == 200
        assert part0.json()["received_bytes"] == 10

        part1 = client.put(f"/api/v2/imports/{imp_id}/parts/1", content=payload[10:])
        assert part1.status_code == 200
        assert part1.json()["received_bytes"] == len(payload)

        done = client.post(f"/api/v2/imports/{imp_id}/complete")
        assert done.status_code == 200
        assert done.json()["state"] == "ready"


class TestWorkerLease:
    def test_atomic_claim_and_stale_recovery(self, tmp_path: Path):
        settings = Settings(
            media_root=tmp_path / "media",
            database_url=f"sqlite:///{(tmp_path / 'lease.db').as_posix()}",
        )
        engine = create_db_engine(settings)
        Base.metadata.create_all(bind=engine)
        SessionLocal = create_session_factory(engine)

        with SessionLocal() as db:
            usr = User(username="owner", role="owner", password_hash="hash")
            db.add(usr)
            db.flush()
            ana = Analysis(
                owner_id=usr.id,
                result_json="{}",
                policy_status="approved",
                expires_at=utcnow() + timedelta(hours=1),
            )
            db.add(ana)
            db.flush()
            job = Job(
                owner_id=usr.id,
                analysis_id=ana.id,
                profile_json='{"mode":"original"}',
                idempotency_key="idem-1",
                payload_hash="abc",
                state="queued",
            )
            db.add(job)
            db.commit()
            job_id = job.id

        with SessionLocal() as db1, SessionLocal() as db2:
            claimed = claim_next_job(db1, "worker-1", lease_seconds=30)
            assert claimed is not None
            assert claimed.id == job_id
            assert claimed.lease_owner == "worker-1"
            assert renew_lease(db1, job_id, "worker-1", lease_seconds=60) is True

            # Mark active with expired lease and verify recovery by worker-2
            claimed.state = "processing"
            claimed.lease_until = utcnow() - timedelta(seconds=5)
            db1.commit()

            recovered = claim_next_job(db2, "worker-2", lease_seconds=30)
            assert recovered is not None
            assert recovered.lease_owner == "worker-2"
