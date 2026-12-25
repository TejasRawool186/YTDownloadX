"""Bounded FFmpeg subprocess runner with structured progress and process-tree cancellation."""

from __future__ import annotations

import shutil
import subprocess
import time
from collections.abc import Callable


class FFmpegExecutionError(RuntimeError):
    """Raised when FFmpeg fails, times out, or is cancelled."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def run_ffmpeg(
    args: list[str],
    *,
    duration_seconds: float | None = None,
    timeout_seconds: int = 7200,
    is_cancelled: Callable[[], bool] | None = None,
    on_progress: Callable[[float | None], None] | None = None,
) -> None:
    """Execute FFmpeg with argument list (no shell), progress reporting, and cancellation."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FFmpegExecutionError("DEPENDENCY_MISSING", "ffmpeg is not available.")

    cmd = [ffmpeg, "-hide_banner", "-nostats", "-progress", "pipe:1", *args]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        shell=False,
    )
    started = time.monotonic()

    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if is_cancelled and is_cancelled():
                _terminate_proc(proc)
                raise FFmpegExecutionError("CANCELLED", "Job cancelled by user.")
            if time.monotonic() - started > timeout_seconds:
                _terminate_proc(proc)
                raise FFmpegExecutionError("PROCESS_TIMEOUT", "FFmpeg exceeded maximum runtime.")

            line = line.strip()
            if line.startswith("out_time_us=") and on_progress and duration_seconds and duration_seconds > 0:
                try:
                    us = int(line.split("=", 1)[1])
                    pct = min(99.0, max(0.0, (us / 1_000_000.0) / duration_seconds * 100.0))
                    on_progress(round(pct, 1))
                except ValueError:
                    pass

        rc = proc.wait(timeout=10)
        if rc != 0:
            stderr_tail = (proc.stderr.read() if proc.stderr else "")[-400:]
            raise FFmpegExecutionError("PROCESS_FAILED", f"FFmpeg exited with code {rc}: {stderr_tail}")
    except subprocess.TimeoutExpired as exc:
        _terminate_proc(proc)
        raise FFmpegExecutionError("PROCESS_TIMEOUT", "FFmpeg did not exit in time.") from exc


def _terminate_proc(proc: subprocess.Popen[str]) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
