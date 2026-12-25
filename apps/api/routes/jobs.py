"""Job creation, idempotency, status, cancellation, and retry endpoints."""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import tempfile
import zipfile
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from apps.api.auth import get_current_user, get_db
from apps.api.errors import AppError
from apps.api.models import Analysis, Artifact, Job, JobEvent, JobItem, User, utcnow
from packages.media_core.paths import ensure_contained_path, sanitize_filename
from packages.media_core.planner import JobProfile

router = APIRouter(prefix="/jobs", tags=["jobs"])


class CreateJobRequest(BaseModel):
    analysis_id: str
    profile: JobProfile = Field(default_factory=JobProfile)
    item_ids: list[str] = Field(min_length=1, max_length=50)
    idempotency_key: str = Field(min_length=1, max_length=128)


class ArtifactRefOut(BaseModel):
    id: str
    filename: str
    mime: str
    bytes: int


class JobOut(BaseModel):
    job_id: str
    state: str
    stage: str
    attempt: int
    revision: int
    error_code: str | None = None
    artifacts: list[ArtifactRefOut] = Field(default_factory=list)


def _serialize_job(db: Session, job: Job) -> JobOut:
    item_ids = [it.id for it in job.items]
    artifacts: list[ArtifactRefOut] = []
    if item_ids:
        rows = db.scalars(select(Artifact).where(Artifact.item_id.in_(item_ids))).all()
        artifacts = [ArtifactRefOut(id=a.id, filename=a.filename, mime=a.mime, bytes=a.bytes) for a in rows]
    return JobOut(
        job_id=job.id,
        state=job.state,
        stage=job.stage,
        attempt=job.attempt,
        revision=job.revision,
        error_code=job.error_code,
        artifacts=artifacts,
    )


def _get_owned_job(db: Session, job_id: str, owner_id: str) -> Job:
    job = db.get(Job, job_id)
    if not job or job.owner_id != owner_id:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Job not found",
            detail="The requested job does not exist.",
        )
    return job


@router.post("", response_model=JobOut, status_code=202)
def create_job(
    body: CreateJobRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    """Create a persistent job with idempotency enforcement."""
    settings = request.app.state.settings
    if len(body.item_ids) > settings.max_batch_items:
        raise AppError(
            status_code=400,
            error_code="INVALID_SOURCE",
            title="Batch limit exceeded",
            detail=f"Maximum {settings.max_batch_items} items per job.",
        )

    payload_canonical = json.dumps(
        {
            "analysis_id": body.analysis_id,
            "profile": body.profile.model_dump(),
            "item_ids": body.item_ids,
        },
        sort_keys=True,
    )
    payload_hash = hashlib.sha256(payload_canonical.encode("utf-8")).hexdigest()

    existing = db.scalar(
        select(Job).where(Job.owner_id == user.id, Job.idempotency_key == body.idempotency_key)
    )
    if existing:
        if existing.payload_hash != payload_hash:
            raise AppError(
                status_code=409,
                error_code="INVALID_SOURCE",
                title="Idempotency conflict",
                detail="Idempotency key was reused with a different payload.",
            )
        return _serialize_job(db, existing)

    analysis = db.get(Analysis, body.analysis_id)
    if not analysis or analysis.owner_id != user.id:
        raise AppError(
            status_code=404,
            error_code="METADATA_EXPIRED",
            title="Analysis not found",
            detail="The referenced analysis does not exist.",
        )

    settings.media_root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(settings.media_root).free < settings.min_free_disk_bytes:
        raise AppError(
            status_code=507,
            error_code="STORAGE_LIMIT",
            title="Insufficient disk space",
            detail="Free disk space is below the minimum configured reserve.",
        )

    job = Job(
        owner_id=user.id,
        analysis_id=analysis.id,
        profile_json=body.profile.model_dump_json(),
        state="queued",
        stage="waiting",
        idempotency_key=body.idempotency_key,
        payload_hash=payload_hash,
        retention_until=utcnow() + timedelta(hours=settings.artifact_ttl_hours),
    )
    db.add(job)
    db.flush()

    for item_id in body.item_ids:
        db.add(JobItem(job_id=job.id, stable_source_id=item_id, state="queued"))

    db.add(
        JobEvent(
            job_id=job.id,
            revision=1,
            event_type="snapshot",
            event_json=json.dumps({"state": "queued", "stage": "waiting"}),
        )
    )
    db.commit()
    db.refresh(job)
    return _serialize_job(db, job)


@router.get("/{job_id}/events")
async def stream_job_events(
    job_id: str,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    once: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream job events via SSE with monotonic revision and Last-Event-ID reconnect."""
    job = _get_owned_job(db, job_id, user.id)
    try:
        start_rev = int(last_event_id) if last_event_id is not None else 0
    except ValueError:
        start_rev = 0

    session_factory = request.app.state.session_factory

    async def _event_stream():
        cursor = start_rev
        while True:
            with session_factory() as s:
                events = s.scalars(
                    select(JobEvent)
                    .where(JobEvent.job_id == job.id, JobEvent.revision > cursor)
                    .order_by(JobEvent.revision.asc())
                ).all()
                fresh_job = s.get(Job, job.id)
                is_terminal = fresh_job is not None and fresh_job.state in (
                    "completed",
                    "failed",
                    "cancelled",
                )

            for ev in events:
                cursor = ev.revision
                yield f"id: {ev.revision}\nevent: {ev.event_type}\ndata: {ev.event_json}\n\n"

            if is_terminal or once:
                break

            yield "event: heartbeat\ndata: {}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{job_id}/archive")
def download_job_archive(
    job_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Package all artifacts of an owned job into a Zip64 (ZIP_STORED) archive."""
    job = _get_owned_job(db, job_id, user.id)
    item_ids = [it.id for it in job.items]
    artifacts = db.scalars(select(Artifact).where(Artifact.item_id.in_(item_ids))).all() if item_ids else []
    if not artifacts:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="No artifacts available",
            detail="This job has no artifacts to archive.",
        )

    artifacts_root = request.app.state.settings.media_root / "artifacts"
    tmp_zip = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    tmp_zip.close()

    with zipfile.ZipFile(tmp_zip.name, mode="w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        seen_names: set[str] = set()
        for art in artifacts:
            file_path = ensure_contained_path(artifacts_root, art.storage_key)
            if not file_path.is_file():
                continue
            arcname = sanitize_filename(art.filename)
            if arcname in seen_names:
                arcname = f"{art.id[:8]}_{arcname}"
            seen_names.add(arcname)
            zf.write(file_path, arcname=arcname)

    return FileResponse(
        path=tmp_zip.name,
        media_type="application/zip",
        filename=f"{job.id}.zip",
        background=BackgroundTask(lambda p=tmp_zip.name: _unlink_quiet(p)),
    )


def _unlink_quiet(path: str) -> None:
    import os

    try:
        os.unlink(path)
    except OSError:
        pass


@router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an owned job record and remove its artifacts from disk."""
    job = _get_owned_job(db, job_id, user.id)
    if job.state in ("analyzing", "transferring", "verifying_input", "processing", "verifying_output"):
        raise AppError(
            status_code=409,
            error_code="INVALID_SOURCE",
            title="Job active",
            detail="Cancel an active job before deleting it.",
        )

    artifacts_root = request.app.state.settings.media_root / "artifacts"
    item_ids = [it.id for it in job.items]
    if item_ids and artifacts_root.exists():
        for art in db.scalars(select(Artifact).where(Artifact.item_id.in_(item_ids))).all():
            try:
                p = ensure_contained_path(artifacts_root, art.storage_key)
                if p.is_file():
                    p.unlink()
            except ValueError:
                pass

    db.delete(job)
    db.commit()


@router.get("", response_model=list[JobOut])
def list_jobs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    """List jobs owned by the current user, newest first."""
    rows = db.scalars(
        select(Job).where(Job.owner_id == user.id).order_by(Job.created_at.desc()).limit(50)
    ).all()
    return [_serialize_job(db, j) for j in rows]


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    """Get an owned job status and artifact references."""
    job = _get_owned_job(db, job_id, user.id)
    return _serialize_job(db, job)


@router.post("/{job_id}/cancel", response_model=JobOut, status_code=202)
def cancel_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    """Cancel a queued or active job."""
    job = _get_owned_job(db, job_id, user.id)
    if job.state in ("completed", "failed", "cancelled"):
        raise AppError(
            status_code=409,
            error_code="CANCELLED",
            title="Job already terminal",
            detail=f"Cannot cancel job in state '{job.state}'.",
        )
    if job.state == "queued":
        job.state = "cancelled"
        job.stage = "cancelled"
        job.error_code = "CANCELLED"
    else:
        job.state = "cancelling"
        job.stage = "cancelling"
    job.revision += 1
    db.commit()
    db.refresh(job)
    return _serialize_job(db, job)


@router.post("/{job_id}/retry", response_model=JobOut, status_code=202)
def retry_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    """Re-queue a failed or cancelled job as a new attempt."""
    job = _get_owned_job(db, job_id, user.id)
    if job.state not in ("failed", "cancelled"):
        raise AppError(
            status_code=409,
            error_code="INVALID_SOURCE",
            title="Job not retryable",
            detail=f"Cannot retry job in state '{job.state}'.",
        )
    job.state = "queued"
    job.stage = "waiting"
    job.error_code = None
    job.attempt += 1
    job.revision += 1
    job.lease_owner = None
    job.lease_until = None
    db.commit()
    db.refresh(job)
    return _serialize_job(db, job)
