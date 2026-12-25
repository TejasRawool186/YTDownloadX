"""Media analysis endpoints for YouTube URLs, local imports, and policy-gated sources."""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.errors import AppError
from apps.api.models import Analysis, ImportSession, SourceRef, User, utcnow
from packages.adapters.youtube_ytdlp import YouTubeMetadata, fetch_youtube_metadata, is_youtube_url
from packages.media_core.ffprobe import MediaSnapshot, ProbeError, probe_media_file
from packages.media_core.paths import ensure_contained_path
from packages.media_core.source_policy import SourcePolicyError, validate_approved_url

router = APIRouter(prefix="/analyses", tags=["analyses"])


class CreateAnalysisRequest(BaseModel):
    import_id: str | None = None
    source_url: str | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "CreateAnalysisRequest":
        if bool(self.import_id) == bool(self.source_url):
            raise ValueError("Provide exactly one of import_id or source_url.")
        return self


class AnalysisOut(BaseModel):
    id: str
    policy_status: str
    snapshot: MediaSnapshot
    youtube: YouTubeMetadata | None = None


def _parse_analysis_payload(raw_json: str) -> tuple[MediaSnapshot, YouTubeMetadata | None]:
    data = json.loads(raw_json)
    if isinstance(data, dict) and "snapshot" in data:
        snap = MediaSnapshot.model_validate(data["snapshot"])
        yt = YouTubeMetadata.model_validate(data["youtube"]) if data.get("youtube") else None
        return snap, yt
    return MediaSnapshot.model_validate(data), None


@router.post("", response_model=AnalysisOut, status_code=201)
def create_analysis(
    body: CreateAnalysisRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    """Inspect a YouTube URL, completed local import, or approved HTTP source."""
    settings = request.app.state.settings

    if body.source_url:
        cleaned_url = body.source_url.strip()
        if is_youtube_url(cleaned_url):
            try:
                snapshot, yt_meta = fetch_youtube_metadata(cleaned_url)
            except Exception as exc:
                raise AppError(
                    status_code=400,
                    error_code="SOURCE_UNAVAILABLE",
                    title="Could not fetch YouTube metadata",
                    detail="Unable to inspect this YouTube URL. It may be private, unavailable, or invalid.",
                ) from exc

            src = SourceRef(
                owner_id=user.id,
                provider="youtube_ytdlp",
                sanitized_locator=cleaned_url,
                scope="youtube_public",
            )
            db.add(src)
            db.flush()

            payload = json.dumps({"snapshot": snapshot.model_dump(), "youtube": yt_meta.model_dump()})
            analysis = Analysis(
                owner_id=user.id,
                source_ref_id=src.id,
                result_json=payload,
                policy_status="approved",
                expires_at=utcnow() + timedelta(minutes=settings.metadata_ttl_minutes),
            )
            db.add(analysis)
            db.commit()
            db.refresh(analysis)
            return AnalysisOut(
                id=analysis.id, policy_status=analysis.policy_status, snapshot=snapshot, youtube=yt_meta
            )

        try:
            decision = validate_approved_url(cleaned_url, settings.approved_source_hosts)
        except SourcePolicyError as exc:
            raise AppError(
                status_code=403 if exc.code == "SOURCE_RESTRICTED" else 400,
                error_code=exc.code,
                title="Source policy denied",
                detail=exc.message,
            ) from exc

        src = SourceRef(
            owner_id=user.id,
            provider="approved_http",
            sanitized_locator=decision.normalized_url,
            scope="approved_http",
        )
        db.add(src)
        db.flush()
        snapshot = MediaSnapshot(provenance="approved_http")
        analysis = Analysis(
            owner_id=user.id,
            source_ref_id=src.id,
            result_json=snapshot.model_dump_json(),
            policy_status="approved",
            expires_at=utcnow() + timedelta(minutes=settings.metadata_ttl_minutes),
        )
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
        return AnalysisOut(id=analysis.id, policy_status=analysis.policy_status, snapshot=snapshot)

    assert body.import_id is not None
    imp = db.get(ImportSession, body.import_id)
    if not imp or imp.owner_id != user.id:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Import not found",
            detail="The requested import session does not exist.",
        )
    if imp.state != "ready":
        raise AppError(
            status_code=409,
            error_code="INVALID_SOURCE",
            title="Import not ready",
            detail="Complete the import upload before running analysis.",
        )

    staging_root = settings.media_root / "staging"
    file_path = ensure_contained_path(staging_root, imp.staging_key)
    try:
        snapshot = probe_media_file(file_path)
    except ProbeError as exc:
        raise AppError(
            status_code=422,
            error_code="INVALID_SOURCE",
            title="Media inspection failed",
            detail=str(exc),
        ) from exc

    analysis = Analysis(
        owner_id=user.id,
        import_id=imp.id,
        result_json=snapshot.model_dump_json(),
        policy_status="approved",
        expires_at=utcnow() + timedelta(minutes=settings.metadata_ttl_minutes),
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return AnalysisOut(id=analysis.id, policy_status=analysis.policy_status, snapshot=snapshot)


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(
    analysis_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    """Fetch an owned analysis snapshot."""
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.owner_id != user.id:
        raise AppError(
            status_code=404,
            error_code="METADATA_EXPIRED",
            title="Analysis not found",
            detail="The requested analysis does not exist.",
        )
    snap, yt_meta = _parse_analysis_payload(analysis.result_json)
    return AnalysisOut(
        id=analysis.id,
        policy_status=analysis.policy_status,
        snapshot=snap,
        youtube=yt_meta,
    )
