"""Health, readiness, and capabilities endpoints."""

from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.models import User
from packages.media_core.probe import probe_media_binaries

router = APIRouter(tags=["health"])


class BinaryCapability(BaseModel):
    available: bool
    version: str | None = None


class CapabilitiesOut(BaseModel):
    app_mode: str
    binaries: dict[str, BinaryCapability]
    video_profiles: list[str]
    audio_modes: list[str]
    max_upload_bytes: int
    max_batch_items: int
    approved_source_hosts_count: int


@router.get("/health/live")
def health_live() -> dict[str, str]:
    """Minimal liveness check (no auth required)."""
    return {"status": "ok"}


@router.get("/health/ready")
def health_ready(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """Readiness check verifying DB, media_root free disk, and FFmpeg/FFprobe."""
    settings = request.app.state.settings
    checks: dict[str, object] = {}
    ready = True

    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
        ready = False

    try:
        settings.media_root.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(settings.media_root)
        disk_ok = usage.free >= settings.min_free_disk_bytes
        checks["storage"] = "ok" if disk_ok else "low_disk"
        if not disk_ok:
            ready = False
    except OSError:
        checks["storage"] = "unavailable"
        ready = False

    binaries = probe_media_binaries()
    for name, info in binaries.items():
        checks[name] = "ok" if info.available else "missing"
        if not info.available:
            ready = False

    status_code = 200 if ready else 503
    return JSONResponse(
        status_code=status_code, content={"status": "ready" if ready else "degraded", "checks": checks}
    )


@router.get("/capabilities", response_model=CapabilitiesOut)
def capabilities(request: Request, _user: User = Depends(get_current_user)) -> CapabilitiesOut:
    """Return available profiles, binary readiness, and configured server limits."""
    settings = request.app.state.settings
    binaries = probe_media_binaries()
    return CapabilitiesOut(
        app_mode=settings.app_mode,
        binaries={k: BinaryCapability(available=v.available, version=v.version) for k, v in binaries.items()},
        video_profiles=[
            "original",
            "4320p",
            "2160p",
            "1440p",
            "1080p",
            "720p",
            "480p",
            "360p",
            "universal_mp4",
            "archive_mkv",
            "archive_webm",
        ],
        audio_modes=[
            "original",
            "mp3_320",
            "mp3_v0",
            "mp3_256",
            "mp3_192",
            "mp3_128",
            "aac",
            "opus",
            "flac",
            "wav",
        ],
        max_upload_bytes=settings.max_upload_bytes,
        max_batch_items=settings.max_batch_items,
        approved_source_hosts_count=len(settings.approved_source_hosts),
    )
