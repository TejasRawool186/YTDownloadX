"""Policy-gated HTTP streaming transfer adapter with redirect and Range resume safety."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from packages.media_core.source_policy import SourcePolicyError, validate_approved_url


class TransferError(RuntimeError):
    """Raised when an approved HTTP transfer fails."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True)
class TransferResult:
    """Metadata returned after a completed streaming transfer."""

    final_url: str
    bytes_written: int
    etag: str | None


def download_approved_http(
    url: str,
    dest_path: Path,
    *,
    approved_hosts: list[str],
    max_bytes: int,
    max_retries: int = 3,
    expected_etag: str | None = None,
    resolver: Callable[[str, int], list[str]] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> TransferResult:
    """Stream an approved HTTP(S) resource to ``dest_path`` with redirect and Range guards."""
    try:
        decision = validate_approved_url(url, approved_hosts, resolver=resolver)
    except SourcePolicyError as exc:
        raise TransferError(exc.code, exc.message) from exc
    current_url = decision.normalized_url

    with httpx.Client(follow_redirects=False, timeout=30.0, transport=transport) as client:
        # Resolve up to 3 redirects, validating every hop against source_policy
        for _ in range(4):
            head_resp = client.head(current_url)
            if head_resp.status_code in (301, 302, 303, 307, 308):
                loc = head_resp.headers.get("location")
                if not loc:
                    raise TransferError("SOURCE_UNAVAILABLE", "Redirect missing Location header.")
                try:
                    next_decision = validate_approved_url(loc, approved_hosts, resolver=resolver)
                except SourcePolicyError as exc:
                    raise TransferError(exc.code, exc.message) from exc
                current_url = next_decision.normalized_url
                continue
            if head_resp.status_code in (401, 403):
                raise TransferError("SOURCE_RESTRICTED", f"Origin denied access ({head_resp.status_code}).")
            if head_resp.status_code == 404:
                raise TransferError("SOURCE_UNAVAILABLE", "Remote resource not found (404).")
            break
        else:
            raise TransferError("SOURCE_UNAVAILABLE", "Too many redirects.")

        attempt = 0
        while True:
            attempt += 1
            existing_size = dest_path.stat().st_size if dest_path.exists() else 0
            headers: dict[str, str] = {}
            if existing_size > 0 and expected_etag:
                headers["Range"] = f"bytes={existing_size}-"
                headers["If-Range"] = expected_etag

            try:
                with client.stream("GET", current_url, headers=headers) as resp:
                    if resp.status_code in (401, 403):
                        raise TransferError(
                            "SOURCE_RESTRICTED", f"Origin denied access ({resp.status_code})."
                        )
                    if resp.status_code in (404, 410):
                        raise TransferError(
                            "SOURCE_UNAVAILABLE", f"Resource unavailable ({resp.status_code})."
                        )
                    if resp.status_code == 429 or resp.status_code >= 500:
                        if attempt <= max_retries:
                            retry_after = float(resp.headers.get("retry-after", "0.1"))
                            time.sleep(min(retry_after, 2.0))
                            continue
                        code = "RATE_LIMITED" if resp.status_code == 429 else "TRANSIENT_NETWORK"
                        raise TransferError(code, f"Origin returned {resp.status_code}.", retryable=True)
                    if resp.status_code not in (200, 206):
                        raise TransferError("TRANSIENT_NETWORK", f"Unexpected status {resp.status_code}.")

                    resp_etag = resp.headers.get("etag")
                    append_mode = (
                        resp.status_code == 206
                        and existing_size > 0
                        and expected_etag is not None
                        and (resp_etag is None or resp_etag == expected_etag)
                    )
                    mode = "ab" if append_mode else "wb"
                    written = existing_size if append_mode else 0

                    with dest_path.open(mode) as fh:
                        for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                            written += len(chunk)
                            if written > max_bytes:
                                raise TransferError("STORAGE_LIMIT", "Transfer exceeds MAX_UPLOAD_BYTES.")
                            fh.write(chunk)

                    return TransferResult(final_url=current_url, bytes_written=written, etag=resp_etag)
            except (httpx.TransportError, SourcePolicyError) as exc:
                if isinstance(exc, SourcePolicyError):
                    raise TransferError(exc.code, exc.message) from exc
                if attempt <= max_retries:
                    time.sleep(0.05 * attempt)
                    continue
                raise TransferError("TRANSIENT_NETWORK", str(exc), retryable=True) from exc
