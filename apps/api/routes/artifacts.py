"""Owner-authorized artifact content serving with HTTP Range support."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from apps.api.auth import get_current_user, get_db
from apps.api.errors import AppError
from apps.api.models import Artifact, User
from packages.media_core.paths import ensure_contained_path

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.api_route("/{artifact_id}/content", methods=["GET", "HEAD"])
def get_artifact_content(
    artifact_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Serve an owned artifact with HTTP Range (200/206/416) support."""
    artifact = db.get(Artifact, artifact_id)
    if not artifact or artifact.owner_id != user.id:
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Artifact not found",
            detail="The requested artifact does not exist.",
        )

    artifacts_root = request.app.state.settings.media_root / "artifacts"
    file_path = ensure_contained_path(artifacts_root, artifact.storage_key)
    if not file_path.is_file():
        raise AppError(
            status_code=404,
            error_code="INVALID_SOURCE",
            title="Artifact file missing",
            detail="Artifact file is no longer present on disk.",
        )

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")
    disposition = f'attachment; filename="{artifact.filename}"'

    if not range_header:
        return FileResponse(
            path=file_path,
            media_type=artifact.mime,
            filename=artifact.filename,
            headers={"Accept-Ranges": "bytes", "Content-Disposition": disposition},
        )

    if not range_header.startswith("bytes="):
        raise AppError(
            status_code=416,
            error_code="INVALID_SOURCE",
            title="Invalid Range header",
            detail="Range unit must be bytes.",
        )

    spec = range_header.removeprefix("bytes=").split(",")[0].strip()
    start_str, _, end_str = spec.partition("-")
    try:
        if start_str == "":
            suffix = int(end_str)
            start = max(0, file_size - suffix)
            end = file_size - 1
        else:
            start = int(start_str)
            end = int(end_str) if end_str else file_size - 1
    except ValueError as exc:
        raise AppError(
            status_code=416,
            error_code="INVALID_SOURCE",
            title="Invalid Range",
            detail="Malformed byte range.",
        ) from exc

    if start < 0 or start >= file_size or end < start:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    end = min(end, file_size - 1)
    length = end - start + 1

    def _iter_range():
        remaining = length
        with file_path.open("rb") as fh:
            fh.seek(start)
            while remaining > 0:
                chunk = fh.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        _iter_range(),
        status_code=206,
        media_type=artifact.mime,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(length),
            "Accept-Ranges": "bytes",
            "Content-Disposition": disposition,
        },
    )
