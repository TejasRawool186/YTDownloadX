"""Fail-closed source URL and SSRF policy enforcement."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlparse


class SourcePolicyError(ValueError):
    """Raised when a URL or resolved IP violates the source policy."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class PolicyDecision:
    """Result of evaluating a source URL against the policy gate."""

    normalized_url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


def is_forbidden_ip(ip_str: str) -> bool:
    """Return True if the IP is loopback, private, link-local, reserved, or multicast."""
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_approved_url(
    raw_url: str,
    approved_hosts: Iterable[str],
    *,
    resolver: Callable[[str, int], list[str]] | None = None,
) -> PolicyDecision:
    """Validate that a URL is HTTPS/HTTP, allowlisted, and resolves only to public IPs.

    Fails closed when ``approved_hosts`` is empty.
    """
    if not isinstance(raw_url, str):
        raise SourcePolicyError("INVALID_SOURCE", "URL must be a string.")
    cleaned = raw_url.strip()
    if not cleaned or len(cleaned) > 2048:
        raise SourcePolicyError("INVALID_SOURCE", "URL is empty or exceeds 2048 characters.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("https", "http"):
        raise SourcePolicyError("INVALID_SOURCE", "Only http(s) URLs are supported.")
    if parsed.username or parsed.password:
        raise SourcePolicyError("INVALID_SOURCE", "Credentials in URLs are not permitted.")
    if not parsed.hostname:
        raise SourcePolicyError("INVALID_SOURCE", "URL must include a hostname.")

    host = parsed.hostname.lower().rstrip(".")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if port not in (80, 443):
        raise SourcePolicyError("SOURCE_RESTRICTED", "Only standard ports 80 and 443 are permitted.")

    allowlist = {h.strip().lower().rstrip(".") for h in approved_hosts if h.strip()}
    if not allowlist or host not in allowlist:
        raise SourcePolicyError(
            "SOURCE_RESTRICTED",
            "Source host is not in APPROVED_SOURCE_HOSTS.",
        )

    resolve_fn = resolver or _default_resolve
    try:
        ips = resolve_fn(host, port)
    except OSError as exc:
        raise SourcePolicyError("SOURCE_UNAVAILABLE", f"DNS resolution failed for host: {host}") from exc

    if not ips:
        raise SourcePolicyError("SOURCE_UNAVAILABLE", f"No addresses resolved for host: {host}")

    for ip in ips:
        if is_forbidden_ip(ip):
            raise SourcePolicyError(
                "SOURCE_RESTRICTED",
                "Resolved destination IP is private, loopback, or otherwise forbidden.",
            )

    return PolicyDecision(
        normalized_url=cleaned,
        host=host,
        port=port,
        resolved_ips=tuple(ips),
    )


def _default_resolve(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip = str(sockaddr[0])
            if ip not in ips:
                ips.append(ip)
    return ips
