"""Binary capability probing for FFmpeg and FFprobe (no shell execution)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class BinaryStatus:
    """Availability and version summary for a required CLI binary."""

    name: str
    available: bool
    version: str | None = None


def _probe_binary(name: str) -> BinaryStatus:
    exe = shutil.which(name)
    if not exe:
        return BinaryStatus(name=name, available=False, version=None)
    try:
        proc = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            shell=False,
        )
        first_line = (proc.stdout or "").splitlines()[0].strip() if proc.stdout else None
        return BinaryStatus(name=name, available=proc.returncode == 0, version=first_line)
    except (OSError, subprocess.TimeoutExpired):
        return BinaryStatus(name=name, available=False, version=None)


def probe_media_binaries() -> dict[str, BinaryStatus]:
    """Return readiness status for ffmpeg and ffprobe."""
    return {
        "ffmpeg": _probe_binary("ffmpeg"),
        "ffprobe": _probe_binary("ffprobe"),
    }
