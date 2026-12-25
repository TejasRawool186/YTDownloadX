"""Isolated media worker job executor supporting YouTube yt-dlp and local imports."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from apps.api.models import Analysis, Artifact, ImportSession, Job, JobEvent, JobItem, SourceRef, utcnow
from packages.adapters.youtube_ytdlp import YouTubeMetadata, download_youtube_urls
from packages.media_core.config import Settings
from packages.media_core.ffprobe import MediaSnapshot, ProbeError, probe_media_file
from packages.media_core.paths import ensure_contained_path, sanitize_filename
from packages.media_core.planner import JobProfile, build_execution_plan
from packages.media_core.runner import FFmpegExecutionError, run_ffmpeg
from packages.worker.lease import claim_next_job, renew_lease


def _emit_event(db: Session, job: Job, event_type: str, payload: dict[str, object]) -> None:
    job.revision += 1
    db.add(
        JobEvent(
            job_id=job.id,
            revision=job.revision,
            event_type=event_type,
            event_json=json.dumps(payload),
        )
    )
    db.commit()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse_analysis(raw_json: str) -> tuple[MediaSnapshot, YouTubeMetadata | None]:
    data = json.loads(raw_json)
    if isinstance(data, dict) and "snapshot" in data:
        snap = MediaSnapshot.model_validate(data["snapshot"])
        yt = YouTubeMetadata.model_validate(data["youtube"]) if data.get("youtube") else None
        return snap, yt
    return MediaSnapshot.model_validate(data), None


def process_one_job(
    session_factory: sessionmaker[Session],
    settings: Settings,
    worker_id: str = "worker-1",
) -> str | None:
    """Claim and execute a single queued job. Returns job_id if processed, else None."""
    with session_factory() as db:
        job = claim_next_job(db, worker_id=worker_id, lease_seconds=120)
        if not job:
            return None
        job_id = job.id

    with session_factory() as db:
        job = db.get(Job, job_id)
        if not job:
            return None

        analysis = db.get(Analysis, job.analysis_id)
        if not analysis:
            job.state = "failed"
            job.stage = "failed"
            job.error_code = "METADATA_EXPIRED"
            _emit_event(db, job, "terminal", {"state": "failed", "error_code": "METADATA_EXPIRED"})
            return job_id

        staging_root = settings.media_root / "staging"
        artifacts_root = settings.media_root / "artifacts"
        artifacts_root.mkdir(parents=True, exist_ok=True)
        work_root = ensure_contained_path(staging_root, f"work_{job.id}")
        work_root.mkdir(parents=True, exist_ok=True)

        def _is_cancelled() -> bool:
            with session_factory() as check_db:
                fresh = check_db.get(Job, job_id)
                return fresh is not None and fresh.state == "cancelling"

        last_transfer = 0.0

        def _on_transfer(pct: float | None, speed: float | None, eta: float | None) -> None:
            nonlocal last_transfer
            now = time.monotonic()
            if now - last_transfer < 0.5:
                return
            last_transfer = now
            renew_lease(db, job_id, worker_id, lease_seconds=120)
            _emit_event(db, job, "progress", {"progress": pct, "speed": speed, "eta": eta})

        def _on_progress(pct: float | None) -> None:
            renew_lease(db, job_id, worker_id, lease_seconds=120)
            if pct is not None:
                _emit_event(db, job, "progress", {"progress": pct})

        try:
            snapshot, yt_meta = _parse_analysis(analysis.result_json)
            profile = JobProfile.model_validate_json(job.profile_json)
            items = db.scalars(select(JobItem).where(JobItem.job_id == job.id)).all()

            if analysis.source_ref_id:
                src = db.get(SourceRef, analysis.source_ref_id)
                if not src or src.provider != "youtube_ytdlp":
                    raise ValueError("INVALID_SOURCE: unsupported source provider.")

                target_urls: list[str] = []
                if yt_meta and yt_meta.type == "playlist":
                    entry_map = {e.id: e.url for e in yt_meta.entries}
                    for it in items:
                        if it.stable_source_id in entry_map:
                            target_urls.append(entry_map[it.stable_source_id])
                elif yt_meta and yt_meta.video:
                    target_urls.append(yt_meta.video.url)
                else:
                    target_urls.append(src.sanitized_locator)

                if not target_urls:
                    raise ValueError("INVALID_SOURCE: no valid items selected.")

                job.state = "transferring"
                job.stage = "downloading"
                _emit_event(db, job, "stage_changed", {"stage": "downloading"})

                downloaded_files = download_youtube_urls(
                    target_urls,
                    work_root,
                    profile,
                    on_transfer=_on_transfer,
                    is_cancelled=_is_cancelled,
                )
                if not downloaded_files:
                    raise FFmpegExecutionError("OUTPUT_INVALID", "No media files produced.")

                job.state = "verifying_output"
                job.stage = "verifying_output"
                _emit_event(db, job, "stage_changed", {"stage": "verifying_output"})

                for idx, out_file in enumerate(downloaded_files):
                    verified_snapshot = probe_media_file(out_file)
                    safe_name = sanitize_filename(out_file.name)
                    storage_key = f"{job.id}_{idx}_{safe_name}"
                    final_path = ensure_contained_path(artifacts_root, storage_key)
                    os.replace(out_file, final_path)

                    size_bytes = final_path.stat().st_size
                    mime = mimetypes.guess_type(final_path.name)[0] or "application/octet-stream"
                    item_ref = items[idx] if idx < len(items) else items[0]
                    item_ref.state = "completed"
                    item_ref.actual_bytes = size_bytes

                    artifact = Artifact(
                        item_id=item_ref.id,
                        owner_id=job.owner_id,
                        storage_key=storage_key,
                        filename=safe_name,
                        mime=mime,
                        bytes=size_bytes,
                        checksum=_sha256_file(final_path),
                        verified_media_json=verified_snapshot.model_dump_json(),
                        expires_at=utcnow() + timedelta(hours=settings.artifact_ttl_hours),
                    )
                    db.add(artifact)
                    db.flush()
                    _emit_event(
                        db,
                        job,
                        "artifact_ready",
                        {"artifact_id": artifact.id, "filename": artifact.filename, "bytes": artifact.bytes},
                    )

                job.state = "completed"
                job.stage = "completed"
                job.lease_owner = None
                job.lease_until = None
                _emit_event(db, job, "terminal", {"state": "completed"})
                return job_id

            # Local import processing path
            if not analysis.import_id:
                raise ValueError("INVALID_SOURCE: analysis has neither import nor source.")

            imp = db.get(ImportSession, analysis.import_id)
            if not imp or imp.state != "ready":
                raise ValueError("INVALID_SOURCE: import session is not ready.")

            input_path = ensure_contained_path(staging_root, imp.staging_key)
            if not input_path.is_file():
                raise ValueError("INVALID_SOURCE: staged import file missing.")

            job.state = "verifying_input"
            job.stage = "verifying_input"
            _emit_event(db, job, "stage_changed", {"stage": "verifying_input"})

            stem_name = Path(sanitize_filename(imp.filename)).stem or "output"
            output_stem = ensure_contained_path(work_root, stem_name)
            plan = build_execution_plan(snapshot, profile, input_path, output_stem)
            staged_output = output_stem.with_suffix(plan.output_ext)

            job.state = "processing"
            job.stage = "processing"
            _emit_event(db, job, "stage_changed", {"stage": "processing", "strategy": plan.strategy})

            run_ffmpeg(
                plan.ffmpeg_args,
                duration_seconds=snapshot.duration,
                timeout_seconds=settings.max_job_runtime_seconds,
                is_cancelled=_is_cancelled,
                on_progress=_on_progress,
            )

            job.state = "verifying_output"
            job.stage = "verifying_output"
            _emit_event(db, job, "stage_changed", {"stage": "verifying_output"})

            if not staged_output.is_file() or staged_output.stat().st_size == 0:
                raise FFmpegExecutionError("OUTPUT_INVALID", "Produced output file is missing or empty.")

            verified_snapshot = probe_media_file(staged_output)
            final_filename = f"{stem_name}{plan.output_ext}"
            storage_key = f"{job.id}_{final_filename}"
            final_path = ensure_contained_path(artifacts_root, storage_key)
            os.replace(staged_output, final_path)

            checksum = _sha256_file(final_path)
            size_bytes = final_path.stat().st_size

            item = items[0] if items else None
            if item:
                item.state = "completed"
                item.actual_bytes = size_bytes

            artifact = Artifact(
                item_id=item.id if item else job.id,
                owner_id=job.owner_id,
                storage_key=storage_key,
                filename=final_filename,
                mime=plan.mime_type,
                bytes=size_bytes,
                checksum=checksum,
                verified_media_json=verified_snapshot.model_dump_json(),
                expires_at=utcnow() + timedelta(hours=settings.artifact_ttl_hours),
            )
            db.add(artifact)
            db.flush()

            job.state = "completed"
            job.stage = "completed"
            job.lease_owner = None
            job.lease_until = None
            _emit_event(
                db,
                job,
                "artifact_ready",
                {"artifact_id": artifact.id, "filename": artifact.filename, "bytes": artifact.bytes},
            )
            _emit_event(db, job, "terminal", {"state": "completed"})
            return job_id

        except FFmpegExecutionError as exc:
            job.state = "cancelled" if exc.code == "CANCELLED" else "failed"
            job.stage = job.state
            job.error_code = exc.code
            job.lease_owner = None
            job.lease_until = None
            _emit_event(db, job, "terminal", {"state": job.state, "error_code": exc.code})
            return job_id
        except (ProbeError, ValueError) as exc:
            job.state = "failed"
            job.stage = "failed"
            job.error_code = "UNSUPPORTED_PROFILE" if "UNSUPPORTED_PROFILE" in str(exc) else "OUTPUT_INVALID"
            job.lease_owner = None
            job.lease_until = None
            _emit_event(db, job, "terminal", {"state": "failed", "error_code": job.error_code})
            return job_id
        except Exception:
            job.state = "failed"
            job.stage = "failed"
            job.error_code = "PROCESS_FAILED"
            job.lease_owner = None
            job.lease_until = None
            _emit_event(db, job, "terminal", {"state": "failed", "error_code": "PROCESS_FAILED"})
            return job_id
