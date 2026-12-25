"""User settings and redacted operator diagnostics endpoints."""

from __future__ import annotations

import shutil
import sys
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.models import Job, Setting, User
from packages.media_core.probe import probe_media_binaries

router = APIRouter(tags=["system"])


class SettingsPayload(BaseModel):
    default_video_profile: Literal[
        "original", "4320p", "2160p", "1440p", "1080p", "720p", "universal_mp4", "archive_mkv"
    ] = "original"
    default_audio_mode: Literal[
        "original", "mp3_320", "mp3_v0", "mp3_256", "mp3_192", "mp3_128", "aac", "opus", "flac", "wav"
    ] = "original"
    retention_hours: int = Field(default=48, ge=1, le=168)


class DiagnosticsOut(BaseModel):
    app_version: str
    python_version: str
    app_mode: str
    binaries: dict[str, dict[str, object]]
    storage_free_bytes: int
    storage_total_bytes: int
    jobs_by_state: dict[str, int]
    approved_source_hosts_count: int


@router.get("/settings", response_model=SettingsPayload)
def get_settings_route(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettingsPayload:
    """Return validated user preferences, falling back to server defaults."""
    row = db.get(Setting, user.id)
    if not row:
        return SettingsPayload(retention_hours=min(168, request.app.state.settings.artifact_ttl_hours))
    return SettingsPayload.model_validate_json(row.preferences_json)


@router.patch("/settings", response_model=SettingsPayload)
def update_settings_route(
    body: SettingsPayload,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettingsPayload:
    """Update user preferences while enforcing administrator retention caps."""
    max_ttl = max(1, request.app.state.settings.artifact_ttl_hours)
    capped = body.model_copy(update={"retention_hours": min(body.retention_hours, max_ttl)})

    row = db.get(Setting, user.id)
    if not row:
        row = Setting(owner_id=user.id, preferences_json=capped.model_dump_json())
        db.add(row)
    else:
        row.preferences_json = capped.model_dump_json()
    db.commit()
    return capped


@router.get("/diagnostics", response_model=DiagnosticsOut)
def get_diagnostics(
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiagnosticsOut:
    """Redacted diagnostics report (no absolute paths or secrets)."""
    settings = request.app.state.settings
    settings.media_root.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(settings.media_root)
    binaries = probe_media_binaries()

    counts = db.execute(select(Job.state, func.count()).group_by(Job.state)).all()
    jobs_by_state = {str(state): int(cnt) for state, cnt in counts}

    return DiagnosticsOut(
        app_version="2.0.0-alpha",
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        app_mode=settings.app_mode,
        binaries={k: {"available": v.available, "version": v.version} for k, v in binaries.items()},
        storage_free_bytes=usage.free,
        storage_total_bytes=usage.total,
        jobs_by_state=jobs_by_state,
        approved_source_hosts_count=len(settings.approved_source_hosts),
    )
