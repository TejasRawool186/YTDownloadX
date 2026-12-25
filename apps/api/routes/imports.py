"""Staged chunked local media import endpoints."""

from __future__ import annotations

import hashlib
import shutil
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.errors import AppError
from apps.api.models import ImportSession, User, utcnow
from packages.media_core.paths import ensure_contained_path, sanitize_filename

router = APIRouter(prefix="/imports", tags=["imports"])


class CreateImportRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    expected_bytes: int = Field(gt=0)
    checksum: str | None = Field(default=None, max_length=128)


class ImportSessionOut(BaseModel):
    id: str
    filename: str
    expected_bytes: int
    received_bytes: int
    state: str


def _get_owned_import(db: Session, import_id: str, owner_id: str) -> ImportSession:
    imp = db.get(ImportSession, import_id)
    if not imp or imp.owner_id != owner_id:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Import session not found",
            detail="The requested import session does not exist.",
        )
    return imp


@router.post("", response_model=ImportSessionOut, status_code=201)
def create_import(
    body: CreateImportRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportSessionOut:
    """Create a staged upload session after validating size and free disk."""
    settings = request.app.state.settings
    if body.expected_bytes > settings.max_upload_bytes:
        raise AppError(
            status_code=413,
            error_code="STORAGE_LIMIT",
            title="Upload exceeds maximum limit",
            detail=f"Expected size exceeds MAX_UPLOAD_BYTES ({settings.max_upload_bytes}).",
        )

    staging_root = settings.media_root / "staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    free_bytes = shutil.disk_usage(staging_root).free
    if free_bytes - body.expected_bytes < settings.min_free_disk_bytes:
        raise AppError(
            status_code=507,
            error_code="STORAGE_LIMIT",
            title="Insufficient disk space",
            detail="Not enough free disk space to stage this upload.",
        )

    safe_name = sanitize_filename(body.filename)
    imp = ImportSession(
        owner_id=user.id,
        filename=safe_name,
        expected_bytes=body.expected_bytes,
        received_bytes=0,
        checksum=body.checksum,
        state="staged",
        staging_key=f"imports/{safe_name}",
        expires_at=utcnow() + timedelta(hours=settings.artifact_ttl_hours),
    )
    db.add(imp)
    db.flush()
    imp.staging_key = f"{imp.id}_{safe_name}"
    db.commit()
    db.refresh(imp)

    return ImportSessionOut(
        id=imp.id,
        filename=imp.filename,
        expected_bytes=imp.expected_bytes,
        received_bytes=imp.received_bytes,
        state=imp.state,
    )


@router.put("/{import_id}/parts/{part_index}", response_model=ImportSessionOut)
async def upload_part(
    import_id: str,
    part_index: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportSessionOut:
    """Append a bounded upload part to the staged file without buffering in RAM."""
    if part_index < 0:
        raise AppError(
            status_code=400,
            error_code="INVALID_SOURCE",
            title="Invalid part index",
            detail="Part index must be non-negative.",
        )
    imp = _get_owned_import(db, import_id, user.id)
    if imp.state != "staged":
        raise AppError(
            status_code=409,
            error_code="INVALID_SOURCE",
            title="Import not writable",
            detail=f"Import session is in state '{imp.state}'.",
        )

    settings = request.app.state.settings
    staging_root = settings.media_root / "staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    target_path = ensure_contained_path(staging_root, imp.staging_key)

    part_bytes = 0
    with target_path.open("ab") as fh:
        async for chunk in request.stream():
            part_bytes += len(chunk)
            if part_bytes > settings.max_upload_part_bytes:
                raise AppError(
                    status_code=413,
                    error_code="STORAGE_LIMIT",
                    title="Upload part too large",
                    detail=f"Part exceeds max_upload_part_bytes ({settings.max_upload_part_bytes}).",
                )
            if imp.received_bytes + part_bytes > imp.expected_bytes:
                raise AppError(
                    status_code=400,
                    error_code="INVALID_SOURCE",
                    title="Upload size mismatch",
                    detail="Uploaded bytes exceed declared expected_bytes.",
                )
            fh.write(chunk)

    imp.received_bytes += part_bytes
    db.commit()
    db.refresh(imp)
    return ImportSessionOut(
        id=imp.id,
        filename=imp.filename,
        expected_bytes=imp.expected_bytes,
        received_bytes=imp.received_bytes,
        state=imp.state,
    )


@router.post("/{import_id}/complete", response_model=ImportSessionOut)
def complete_import(
    import_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportSessionOut:
    """Verify staged file length (and optional sha256 checksum) and mark import ready."""
    imp = _get_owned_import(db, import_id, user.id)
    if imp.state == "ready":
        return ImportSessionOut(
            id=imp.id,
            filename=imp.filename,
            expected_bytes=imp.expected_bytes,
            received_bytes=imp.received_bytes,
            state=imp.state,
        )
    if imp.state != "staged":
        raise AppError(
            status_code=409,
            error_code="INVALID_SOURCE",
            title="Cannot complete import",
            detail=f"Import session is in state '{imp.state}'.",
        )

    staging_root = request.app.state.settings.media_root / "staging"
    target_path = ensure_contained_path(staging_root, imp.staging_key)
    if not target_path.is_file() or target_path.stat().st_size != imp.expected_bytes:
        raise AppError(
            status_code=400,
            error_code="INVALID_SOURCE",
            title="Incomplete upload",
            detail="Stored byte count does not match expected_bytes.",
        )

    if imp.checksum:
        digest = hashlib.sha256()
        with target_path.open("rb") as fh:
            for block in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest().lower() != imp.checksum.lower():
            raise AppError(
                status_code=400,
                error_code="INVALID_SOURCE",
                title="Checksum mismatch",
                detail="Uploaded file SHA-256 does not match declared checksum.",
            )

    imp.state = "ready"
    db.commit()
    db.refresh(imp)
    return ImportSessionOut(
        id=imp.id,
        filename=imp.filename,
        expected_bytes=imp.expected_bytes,
        received_bytes=imp.received_bytes,
        state=imp.state,
    )


@router.delete("/{import_id}", status_code=204)
def delete_import(
    import_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Cancel and delete a staged import session and its temporary file."""
    imp = _get_owned_import(db, import_id, user.id)
    staging_root = request.app.state.settings.media_root / "staging"
    if staging_root.exists():
        try:
            target_path = ensure_contained_path(staging_root, imp.staging_key)
            if target_path.is_file():
                target_path.unlink()
        except ValueError:
            pass
    db.delete(imp)
    db.commit()
