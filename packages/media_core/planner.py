"""Streamcopy-first FFmpeg execution planner."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from packages.media_core.ffprobe import MediaSnapshot


class JobProfile(BaseModel):
    """User-selected output profile for a job."""

    mode: Literal[
        "original",
        "4320p",
        "2160p",
        "1440p",
        "1080p",
        "720p",
        "480p",
        "360p",
        "240p",
        "144p",
        "universal_mp4",
        "archive_mkv",
        "archive_webm",
        "audio_only",
    ] = "original"
    container: Literal["auto", "mp4", "mkv", "webm", "m4a", "mp3", "opus", "flac", "wav"] = "auto"
    audio: Literal[
        "original",
        "mp3_320",
        "mp3_v0",
        "mp3_256",
        "mp3_192",
        "mp3_128",
        "aac",
        "opus",
        "flac",
        "wav",
    ] = "original"
    fallback: Literal["ask", "fail"] = Field(default="fail")


@dataclass(frozen=True)
class ExecutionPlan:
    """Planned FFmpeg operation, output extension, MIME type, and arguments."""

    strategy: Literal["remux", "encode", "audio_extract"]
    output_ext: str
    mime_type: str
    ffmpeg_args: list[str]


def _pick_audio_args(audio_mode: str, source_audio_codec: str | None) -> tuple[str, str, list[str]]:
    if audio_mode == "original":
        codec = (source_audio_codec or "").lower()
        if codec in ("aac", "alac"):
            return ".m4a", "audio/mp4", ["-vn", "-c:a", "copy"]
        if codec == "opus":
            return ".opus", "audio/opus", ["-vn", "-c:a", "copy"]
        if codec == "flac":
            return ".flac", "audio/flac", ["-vn", "-c:a", "copy"]
        if codec == "mp3":
            return ".mp3", "audio/mpeg", ["-vn", "-c:a", "copy"]
        return ".mka", "audio/x-matroska", ["-vn", "-c:a", "copy"]
    if audio_mode == "mp3_320":
        return ".mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-b:a", "320k"]
    if audio_mode == "mp3_v0":
        return ".mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-q:a", "0"]
    if audio_mode == "mp3_256":
        return ".mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-b:a", "256k"]
    if audio_mode == "mp3_192":
        return ".mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"]
    if audio_mode == "mp3_128":
        return ".mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-b:a", "128k"]
    if audio_mode == "aac":
        return ".m4a", "audio/mp4", ["-vn", "-c:a", "aac", "-b:a", "192k"]
    if audio_mode == "opus":
        return ".opus", "audio/opus", ["-vn", "-c:a", "libopus", "-b:a", "160k"]
    if audio_mode == "flac":
        return ".flac", "audio/flac", ["-vn", "-c:a", "flac"]
    if audio_mode == "wav":
        return ".wav", "audio/wav", ["-vn", "-c:a", "pcm_s16le"]
    raise ValueError(f"UNSUPPORTED_PROFILE: unknown audio mode '{audio_mode}'")


def build_execution_plan(
    snapshot: MediaSnapshot,
    profile: JobProfile,
    input_path: Path,
    output_stem: Path,
) -> ExecutionPlan:
    """Build a streamcopy-first FFmpeg execution plan validated against ``snapshot``."""
    video_tracks = [t for t in snapshot.tracks if t.type == "video"]
    audio_tracks = [t for t in snapshot.tracks if t.type == "audio"]
    source_height = max((t.height or 0 for t in video_tracks), default=0)
    source_vcodec = (video_tracks[0].codec or "").lower() if video_tracks else None
    source_acodec = (audio_tracks[0].codec or "").lower() if audio_tracks else None

    # Audio-only extraction / conversion
    if profile.mode == "audio_only" or not video_tracks:
        if not audio_tracks:
            raise ValueError("UNSUPPORTED_PROFILE: source has no audio track.")
        ext, mime, audio_args = _pick_audio_args(profile.audio, source_acodec)
        out_path = output_stem.with_suffix(ext)
        args = ["-y", "-i", str(input_path), "-map", "0:a:0", *audio_args, str(out_path)]
        return ExecutionPlan(
            strategy="remux" if profile.audio == "original" else "audio_extract",
            output_ext=ext,
            mime_type=mime,
            ffmpeg_args=args,
        )

    # Video modes
    if profile.mode == "archive_mkv":
        out_path = output_stem.with_suffix(".mkv")
        return ExecutionPlan(
            strategy="remux",
            output_ext=".mkv",
            mime_type="video/x-matroska",
            ffmpeg_args=["-y", "-i", str(input_path), "-c", "copy", str(out_path)],
        )

    if profile.mode == "archive_webm":
        out_path = output_stem.with_suffix(".webm")
        webm_ok = source_vcodec in ("vp9", "av1", "vp8") and (
            not source_acodec or source_acodec in ("opus", "vorbis")
        )
        if webm_ok:
            args = ["-y", "-i", str(input_path), "-c", "copy", str(out_path)]
            strategy: Literal["remux", "encode"] = "remux"
        else:
            args = [
                "-y",
                "-i",
                str(input_path),
                "-c:v",
                "libvpx-vp9",
                "-crf",
                "30",
                "-b:v",
                "0",
                "-c:a",
                "libopus",
                str(out_path),
            ]
            strategy = "encode"
        return ExecutionPlan(strategy=strategy, output_ext=".webm", mime_type="video/webm", ffmpeg_args=args)

    if profile.mode == "universal_mp4":
        out_path = output_stem.with_suffix(".mp4")
        scale_filter = ["-vf", "scale=-2:min(1080\\,ih)"] if source_height > 1080 else []
        args = [
            "-y",
            "-i",
            str(input_path),
            *scale_filter,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        return ExecutionPlan(strategy="encode", output_ext=".mp4", mime_type="video/mp4", ffmpeg_args=args)

    if profile.mode == "original":
        target_ext = (
            ".mp4"
            if (
                profile.container in ("auto", "mp4")
                and source_vcodec in ("h264", "hevc", "av1")
                and (not source_acodec or source_acodec in ("aac", "mp3", "ac3", "eac3"))
            )
            else ".mkv"
        )
        if profile.container == "mkv":
            target_ext = ".mkv"
        mime = "video/mp4" if target_ext == ".mp4" else "video/x-matroska"
        out_path = output_stem.with_suffix(target_ext)
        args = [
            "-y",
            "-i",
            str(input_path),
            "-c",
            "copy",
            *(["-movflags", "+faststart"] if target_ext == ".mp4" else []),
            str(out_path),
        ]
        return ExecutionPlan(strategy="remux", output_ext=target_ext, mime_type=mime, ffmpeg_args=args)

    # Explicit resolution cap (e.g., 4320p .. 144p) — never upscale
    if profile.mode.endswith("p") and profile.mode[:-1].isdigit():
        target_h = int(profile.mode[:-1])
        if source_height < target_h:
            raise ValueError(
                f"UNSUPPORTED_PROFILE: source height {source_height}p is lower than "
                f"requested {target_h}p; upscaling is disabled."
            )
        out_path = output_stem.with_suffix(".mp4")
        if source_height == target_h and source_vcodec in ("h264", "hevc", "av1"):
            args = ["-y", "-i", str(input_path), "-c", "copy", "-movflags", "+faststart", str(out_path)]
            return ExecutionPlan(strategy="remux", output_ext=".mp4", mime_type="video/mp4", ffmpeg_args=args)

        args = [
            "-y",
            "-i",
            str(input_path),
            "-vf",
            f"scale=-2:{target_h}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        return ExecutionPlan(strategy="encode", output_ext=".mp4", mime_type="video/mp4", ffmpeg_args=args)

    raise ValueError(f"UNSUPPORTED_PROFILE: unsupported mode '{profile.mode}'")
