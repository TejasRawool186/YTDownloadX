"""Expiring scoped QR share creation, revocation, and recipient download."""

from __future__ import annotations

import base64
import hashlib
import io
import secrets
from datetime import timedelta

import qrcode
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.errors import AppError
from apps.api.models import Artifact, Share, User, utcnow
from packages.media_core.paths import ensure_contained_path

router = APIRouter(tags=["shares"])


class ShareOut(BaseModel):
    share_id: str
    share_url: str
    qr_data_url: str
    expires_at: str


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _make_qr_data_url(url: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@router.post("/artifacts/{artifact_id}/share", response_model=ShareOut, status_code=201)
def create_share(
    artifact_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShareOut:
    """Create a short-lived scoped share link and QR code for an owned artifact."""
    artifact = db.get(Artifact, artifact_id)
    if not artifact or artifact.owner_id != user.id:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Artifact not found",
            detail="The requested artifact does not exist.",
        )

    settings = request.app.state.settings
    raw_token = secrets.token_urlsafe(24)
    expires_at = utcnow() + timedelta(minutes=settings.share_ttl_minutes)
    share = Share(
        artifact_id=artifact.id,
        token_hash=_hash_token(raw_token),
        expires_at=expires_at,
        created_by=user.id,
    )
    db.add(share)
    db.commit()
    db.refresh(share)

    base = settings.public_base_url.rstrip("/")
    share_url = f"{base}/api/v2/shares/{raw_token}/content"
    return ShareOut(
        share_id=share.id,
        share_url=share_url,
        qr_data_url=_make_qr_data_url(share_url),
        expires_at=expires_at.isoformat(),
    )


@router.delete("/shares/{share_id}", status_code=204)
def revoke_share(
    share_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Revoke an owned share token."""
    share = db.get(Share, share_id)
    if not share or share.created_by != user.id:
        raise AppError(
            status_code=404,
            error_code="SHARE_EXPIRED",
            title="Share not found",
            detail="The requested share does not exist.",
        )
    share.revoked_at = utcnow()
    db.commit()


@router.get("/shares/{token}/content")
def download_shared_artifact(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    """Recipient endpoint: serve shared artifact if token is valid, unrevoked, and unexpired."""
    share = db.scalar(select(Share).where(Share.token_hash == _hash_token(token)))
    now = utcnow()
    if not share or share.revoked_at is not None:
        raise AppError(
            status_code=410,
            error_code="SHARE_EXPIRED",
            title="Share unavailable",
            detail="This share link has expired or been revoked.",
        )

    expires_at = share.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        raise AppError(
            status_code=410,
            error_code="SHARE_EXPIRED",
            title="Share expired",
            detail="This share link has expired.",
        )

    artifact = db.get(Artifact, share.artifact_id)
    if not artifact:
        raise AppError(
            status_code=404,
            error_code="SHARE_EXPIRED",
            title="Artifact unavailable",
            detail="Shared artifact no longer exists.",
        )

    artifacts_root = request.app.state.settings.media_root / "artifacts"
    file_path = ensure_contained_path(artifacts_root, artifact.storage_key)
    if not file_path.is_file():
        raise AppError(
            status_code=404,
            error_code="SHARE_EXPIRED",
            title="Artifact missing",
            detail="Shared artifact file is no longer on disk.",
        )

    return FileResponse(
        path=file_path,
        media_type=artifact.mime,
        filename=artifact.filename,
        headers={"Accept-Ranges": "bytes"},
    )
