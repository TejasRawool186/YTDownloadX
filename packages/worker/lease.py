"""Atomic job lease claim, heartbeat, and stale-lease recovery."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from apps.api.models import Job, utcnow


def claim_next_job(db: Session, worker_id: str, lease_seconds: int = 60) -> Job | None:
    """Atomically claim the highest-priority queued job (or expired-lease active job)."""
    now = utcnow()
    lease_until = now + timedelta(seconds=lease_seconds)

    candidate = db.scalar(
        select(Job)
        .where(
            or_(
                Job.state == "queued",
                and_(
                    Job.state.in_(
                        ("analyzing", "transferring", "verifying_input", "processing", "verifying_output")
                    ),
                    Job.lease_until.is_not(None),
                    Job.lease_until < now,
                ),
            )
        )
        .order_by(Job.priority.asc(), Job.created_at.asc())
        .limit(1)
    )
    if not candidate:
        return None

    result = db.execute(
        update(Job)
        .where(Job.id == candidate.id, Job.revision == candidate.revision)
        .values(
            lease_owner=worker_id,
            lease_until=lease_until,
            revision=candidate.revision + 1,
            updated_at=now,
        )
    )
    if result.rowcount != 1:
        db.rollback()
        return None

    db.commit()
    db.refresh(candidate)
    return candidate


def renew_lease(db: Session, job_id: str, worker_id: str, lease_seconds: int = 60) -> bool:
    """Extend a worker's lease if it still owns the job."""
    now = utcnow()
    result = db.execute(
        update(Job)
        .where(Job.id == job_id, Job.lease_owner == worker_id)
        .values(lease_until=now + timedelta(seconds=lease_seconds), updated_at=now)
    )
    db.commit()
    return result.rowcount == 1
