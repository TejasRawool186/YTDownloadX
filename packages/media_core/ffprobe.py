"""Structured FFprobe inspection and truthful profile capability derivation."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


class MediaTrack(BaseModel):
    """Normalized stream metadata from FFprobe."""

    track_id: int
    type: Literal["video", "audio", "subtitle", "other"]
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: str | None = None
    bit_depth: int | None = None
    hdr_transfer: str | None = None
    hdr_primaries: str | None = None
    duration: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    language: str | None = None
    bitrate: int | None = None


class ProfileOption(BaseModel):
    """Truthful selectable output profile derived from source tracks."""

    id: str
    label: str
    kind: Literal["video", "audio"]
    native: bool
    note: str | None = None


class MediaSnapshot(BaseModel):
    """Complete probed media snapshot for an import or authorized source."""

    container: str | None = None
    duration: float | None = None
    file_size: int | None = None
    provenance: str = "local_import"
    tracks: list[MediaTrack] = Field(default_factory=list)
    supported_video_profiles: list[ProfileOption] = Field(default_factory=list)
    supported_audio_modes: list[ProfileOption] = Field(default_factory=list)


class ProbeError(RuntimeError):
    """Raised when FFprobe fails or input is not valid media."""


_STANDARD_HEIGHTS = (4320, 2160, 1440, 1080, 720, 480, 360, 240, 144)


def _parse_int(val: Any) -> int | None:
    try:
        return int(val) if val is not None else None
    except (ValueError, TypeError):
        return None


def _parse_float(val: Any) -> float | None:
    try:
        return float(val) if val is not None else None
    except (ValueError, TypeError):
        return None


def _bit_depth_from_pix_fmt(pix_fmt: str | None) -> int | None:
    if not pix_fmt:
        return None
    if "12" in pix_fmt:
        return 12
    if "10" in pix_fmt:
        return 10
    return 8


def probe_media_file(path: Path) -> MediaSnapshot:
    """Run ffprobe JSON inspection on ``path`` without shell execution."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ProbeError("DEPENDENCY_MISSING: ffprobe is not available.")

    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        shell=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise ProbeError("INVALID_SOURCE: ffprobe could not inspect the media file.")

    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError("INVALID_SOURCE: ffprobe returned invalid JSON.") from exc

    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []
    if not streams:
        raise ProbeError("INVALID_SOURCE: no media streams found in file.")

    tracks: list[MediaTrack] = []
    max_height = 0
    has_video = False
    has_audio = False
    audio_is_lossless = False

    for stream in streams:
        codec_type = stream.get("codec_type")
        norm_type: Literal["video", "audio", "subtitle", "other"]
        if codec_type == "video":
            norm_type = "video"
            has_video = True
        elif codec_type == "audio":
            norm_type = "audio"
            has_audio = True
            if (stream.get("codec_name") or "").lower() in (
                "flac",
                "alac",
                "pcm_s16le",
                "pcm_s24le",
                "pcm_s32le",
                "wavpack",
            ):
                audio_is_lossless = True
        elif codec_type == "subtitle":
            norm_type = "subtitle"
        else:
            norm_type = "other"

        height = _parse_int(stream.get("height"))
        if norm_type == "video" and height and height > max_height:
            max_height = height

        tags = stream.get("tags") or {}
        tracks.append(
            MediaTrack(
                track_id=int(stream.get("index", len(tracks))),
                type=norm_type,
                codec=stream.get("codec_name"),
                width=_parse_int(stream.get("width")),
                height=height,
                fps=stream.get("r_frame_rate") if norm_type == "video" else None,
                bit_depth=_bit_depth_from_pix_fmt(stream.get("pix_fmt")) if norm_type == "video" else None,
                hdr_transfer=stream.get("color_transfer"),
                hdr_primaries=stream.get("color_primaries"),
                duration=_parse_float(stream.get("duration") or fmt.get("duration")),
                sample_rate=_parse_int(stream.get("sample_rate")),
                channels=_parse_int(stream.get("channels")),
                language=tags.get("language"),
                bitrate=_parse_int(stream.get("bit_rate")),
            )
        )

    video_profiles: list[ProfileOption] = []
    if has_video:
        video_profiles.append(
            ProfileOption(
                id="original",
                label="Original / Best Source",
                kind="video",
                native=True,
                note="Preserves source codecs and resolution via streamcopy when container allows.",
            )
        )
        for h in _STANDARD_HEIGHTS:
            if max_height >= h:
                is_exact = max_height == h
                video_profiles.append(
                    ProfileOption(
                        id=f"{h}p",
                        label=f"{h}p" + (" (Native)" if is_exact else " (Downscale)"),
                        kind="video",
                        native=is_exact,
                        note=None if is_exact else f"Downscales from {max_height}p source.",
                    )
                )
        video_profiles.extend(
            [
                ProfileOption(
                    id="universal_mp4",
                    label="Universal MP4 (H.264/AAC)",
                    kind="video",
                    native=False,
                    note="Re-encodes to H.264/AAC for broad device compatibility.",
                ),
                ProfileOption(
                    id="archive_mkv",
                    label="Archive MKV (Streamcopy)",
                    kind="video",
                    native=True,
                    note="Remuxes source streams into Matroska without re-encoding.",
                ),
                ProfileOption(
                    id="archive_webm",
                    label="Archive WebM",
                    kind="video",
                    native=False,
                    note="Streamcopies VP9/AV1+Opus or transcodes when incompatible.",
                ),
            ]
        )

    audio_modes: list[ProfileOption] = []
    if has_audio:
        lossy_note = (
            None
            if audio_is_lossless
            else "Source is lossy; lossless exports preserve decoded samples without restoring lost detail."
        )
        audio_modes = [
            ProfileOption(
                id="original",
                label="Original Audio",
                kind="audio",
                native=True,
                note="Streamcopy audio track without re-encoding.",
            ),
            ProfileOption(id="mp3_320", label="MP3 320 kbps CBR", kind="audio", native=False),
            ProfileOption(id="mp3_v0", label="MP3 V0 VBR", kind="audio", native=False),
            ProfileOption(id="mp3_256", label="MP3 256 kbps", kind="audio", native=False),
            ProfileOption(id="mp3_192", label="MP3 192 kbps", kind="audio", native=False),
            ProfileOption(id="mp3_128", label="MP3 128 kbps", kind="audio", native=False),
            ProfileOption(id="aac", label="AAC / M4A", kind="audio", native=False),
            ProfileOption(id="opus", label="Opus", kind="audio", native=False),
            ProfileOption(
                id="flac", label="FLAC (Lossless)", kind="audio", native=audio_is_lossless, note=lossy_note
            ),
            ProfileOption(
                id="wav", label="WAV (PCM 16-bit)", kind="audio", native=audio_is_lossless, note=lossy_note
            ),
        ]

    return MediaSnapshot(
        container=fmt.get("format_name"),
        duration=_parse_float(fmt.get("duration")),
        file_size=_parse_int(fmt.get("size")),
        tracks=tracks,
        supported_video_profiles=video_profiles,
        supported_audio_modes=audio_modes,
    )
