"""Retention cleanup that protects active jobs and open downloads."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.models import Artifact, ImportSession, Job, JobItem, utcnow
from packages.media_core.config import Settings
from packages.media_core.paths import ensure_contained_path

_ACTIVE_STATES = (
    "queued",
    "analyzing",
    "transferring",
    "verifying_input",
    "processing",
    "verifying_output",
    "cancelling",
)


def cleanup_expired_media(db: Session, settings: Settings) -> int:
    """Remove expired artifacts and staged imports not referenced by active jobs."""
    now = utcnow()
    removed = 0

    active_job_ids = set(db.scalars(select(Job.id).where(Job.state.in_(_ACTIVE_STATES))).all())
    protected_item_ids: set[str] = set()
    if active_job_ids:
        protected_item_ids = set(
            db.scalars(select(JobItem.id).where(JobItem.job_id.in_(active_job_ids))).all()
        )

    artifacts_root = settings.media_root / "artifacts"
    if artifacts_root.exists():
        for art in db.scalars(select(Artifact).where(Artifact.expires_at < now)).all():
            if art.item_id in protected_item_ids:
                continue
            try:
                p = ensure_contained_path(artifacts_root, art.storage_key)
                if p.is_file():
                    p.unlink()
            except ValueError:
                pass
            db.delete(art)
            removed += 1

    staging_root = settings.media_root / "staging"
    if staging_root.exists():
        for imp in db.scalars(select(ImportSession).where(ImportSession.expires_at < now)).all():
            try:
                p = ensure_contained_path(staging_root, imp.staging_key)
                if p.is_file():
                    p.unlink()
            except ValueError:
                pass
            db.delete(imp)
            removed += 1

    db.commit()
    return removed
