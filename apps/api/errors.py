"""RFC 9457 Problem Details error handling for FastAPI."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Domain/API error serialized as RFC 9457 Problem Details."""

    def __init__(
        self,
        *,
        status_code: int,
        error_code: str,
        title: str,
        detail: str,
        retryable: bool = False,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.error_code = error_code
        self.title = title
        self.detail = detail
        self.retryable = retryable


def problem_response(
    *,
    status_code: int,
    error_code: str,
    title: str,
    detail: str,
    retryable: bool,
    request_id: str,
) -> JSONResponse:
    """Build an application/problem+json response without stack traces or secrets."""
    return JSONResponse(
        status_code=status_code,
        media_type="application/problem+json",
        content={
            "type": f"https://ytdownloadx.local/errors/{error_code.lower()}",
            "title": title,
            "status": status_code,
            "detail": detail,
            "error_code": error_code,
            "retryable": retryable,
            "request_id": request_id,
        },
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """FastAPI exception handler for AppError."""
    request_id = getattr(request.state, "request_id", "req_unknown")
    return problem_response(
        status_code=exc.status_code,
        error_code=exc.error_code,
        title=exc.title,
        detail=exc.detail,
        retryable=exc.retryable,
        request_id=request_id,
    )
