"""YouTube URL metadata and download adapter powered by yt-dlp + FFmpeg."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import yt_dlp
from pydantic import BaseModel, Field

from packages.media_core.ffprobe import MediaSnapshot, ProfileOption
from packages.media_core.planner import JobProfile
from packages.media_core.runner import FFmpegExecutionError

YOUTUBE_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtu.be",
        "music.youtube.com",
    }
)

_STANDARD_HEIGHTS = (4320, 2160, 1440, 1080, 720, 480, 360, 240, 144)


class YouTubeEntry(BaseModel):
    """Metadata for a single YouTube video or playlist item."""

    id: str
    title: str
    duration: float | None = None
    channel: str | None = None
    thumbnail: str | None = None
    url: str
    resolutions: list[str] = Field(default_factory=list)


class YouTubeMetadata(BaseModel):
    """Normalized metadata returned for a YouTube video or playlist URL."""

    type: Literal["video", "playlist"]
    title: str | None = None
    video: YouTubeEntry | None = None
    entries: list[YouTubeEntry] = Field(default_factory=list)


def is_youtube_url(raw_url: str) -> bool:
    """Return True if ``raw_url`` is a valid HTTP(S) URL targeting a YouTube domain."""
    if not isinstance(raw_url, str):
        return False
    cleaned = raw_url.strip()
    if not cleaned or len(cleaned) > 2048:
        return False
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    if parsed.username or parsed.password or not parsed.hostname:
        return False
    return parsed.hostname.lower().rstrip(".") in YOUTUBE_HOSTS


def _extract_resolutions(info: dict[str, Any]) -> list[str]:
    heights: set[int] = set()
    for fmt in info.get("formats") or []:
        if fmt.get("vcodec") not in (None, "none") and fmt.get("height"):
            try:
                heights.add(int(fmt["height"]))
            except (TypeError, ValueError):
                pass
    return [f"{h}p" for h in sorted(heights, reverse=True)]


def _build_snapshot_from_heights(heights: list[int], duration: float | None) -> MediaSnapshot:
    max_h = max(heights, default=0)
    video_profiles: list[ProfileOption] = [
        ProfileOption(
            id="original",
            label="Best Available (Original)",
            kind="video",
            native=True,
            note="Downloads highest available video+audio and merges without re-encoding.",
        )
    ]
    for h in _STANDARD_HEIGHTS:
        if max_h == 0 or max_h >= h:
            video_profiles.append(
                ProfileOption(
                    id=f"{h}p",
                    label=f"{h}p",
                    kind="video",
                    native=True,
                )
            )
    video_profiles.extend(
        [
            ProfileOption(id="archive_mkv", label="Archive MKV", kind="video", native=True),
            ProfileOption(id="universal_mp4", label="Universal MP4 (H.264/AAC)", kind="video", native=False),
        ]
    )
    audio_modes = [
        ProfileOption(id="original", label="Original Audio", kind="audio", native=True),
        ProfileOption(id="mp3_320", label="MP3 320 kbps", kind="audio", native=False),
        ProfileOption(id="mp3_v0", label="MP3 V0 VBR", kind="audio", native=False),
        ProfileOption(id="mp3_192", label="MP3 192 kbps", kind="audio", native=False),
        ProfileOption(id="mp3_128", label="MP3 128 kbps", kind="audio", native=False),
        ProfileOption(id="aac", label="AAC / M4A", kind="audio", native=False),
        ProfileOption(id="opus", label="Opus", kind="audio", native=False),
        ProfileOption(id="flac", label="FLAC", kind="audio", native=False),
        ProfileOption(id="wav", label="WAV", kind="audio", native=False),
    ]
    return MediaSnapshot(
        duration=duration,
        provenance="youtube_ytdlp",
        supported_video_profiles=video_profiles,
        supported_audio_modes=audio_modes,
    )


def fetch_youtube_metadata(url: str) -> tuple[MediaSnapshot, YouTubeMetadata]:
    """Fetch YouTube video or playlist metadata via yt-dlp without downloading."""
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise ValueError("Could not extract metadata from URL.")

    if info.get("_type") == "playlist" or info.get("entries"):
        entries: list[YouTubeEntry] = []
        for idx, raw in enumerate(info.get("entries") or [], start=1):
            if not raw:
                continue
            vid_id = str(raw.get("id") or idx)
            vid_url = raw.get("url") or raw.get("webpage_url") or f"https://www.youtube.com/watch?v={vid_id}"
            if not str(vid_url).startswith("http"):
                vid_url = f"https://www.youtube.com/watch?v={vid_id}"
            thumbs = raw.get("thumbnails") or []
            thumb = raw.get("thumbnail") or (thumbs[-1].get("url") if thumbs else None)
            if not thumb and len(vid_id) == 11:
                thumb = f"https://i.ytimg.com/vi/{vid_id}/mqdefault.jpg"
            entries.append(
                YouTubeEntry(
                    id=vid_id,
                    title=str(raw.get("title") or f"Video {idx}"),
                    duration=raw.get("duration"),
                    channel=raw.get("uploader") or raw.get("channel"),
                    thumbnail=thumb,
                    url=str(vid_url),
                    resolutions=[f"{h}p" for h in _STANDARD_HEIGHTS],
                )
            )
        meta = YouTubeMetadata(type="playlist", title=info.get("title"), entries=entries)
        snap = _build_snapshot_from_heights([], None)
        return snap, meta

    resolutions = _extract_resolutions(info)
    heights = [int(r[:-1]) for r in resolutions if r[:-1].isdigit()]
    vid_id = str(info.get("id") or "video")
    entry = YouTubeEntry(
        id=vid_id,
        title=str(info.get("title") or "YouTube Video"),
        duration=info.get("duration"),
        channel=info.get("uploader") or info.get("channel"),
        thumbnail=info.get("thumbnail"),
        url=str(info.get("webpage_url") or url),
        resolutions=resolutions,
    )
    meta = YouTubeMetadata(type="video", title=entry.title, video=entry)
    snap = _build_snapshot_from_heights(heights, entry.duration)
    return snap, meta


def _build_ytdlp_format(profile: JobProfile) -> tuple[str, str | None, list[dict[str, Any]]]:
    if profile.mode == "audio_only":
        postprocessors: list[dict[str, Any]] = []
        audio_map = {
            "mp3_320": ("mp3", "320"),
            "mp3_v0": ("mp3", "0"),
            "mp3_256": ("mp3", "256"),
            "mp3_192": ("mp3", "192"),
            "mp3_128": ("mp3", "128"),
            "aac": ("m4a", "192"),
            "opus": ("opus", "160"),
            "flac": ("flac", "0"),
            "wav": ("wav", "0"),
        }
        if profile.audio in audio_map:
            codec, quality = audio_map[profile.audio]
            postprocessors.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": codec,
                    "preferredquality": quality,
                }
            )
        return "bestaudio/best", None, postprocessors

    merge_fmt = "mkv" if profile.mode == "archive_mkv" or profile.container == "mkv" else "mp4"
    if profile.mode.endswith("p") and profile.mode[:-1].isdigit():
        h = int(profile.mode[:-1])
        fmt = f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
    else:
        fmt = "bestvideo+bestaudio/best"
    return fmt, merge_fmt, []


def download_youtube_urls(
    urls: list[str],
    output_dir: Path,
    profile: JobProfile,
    *,
    on_progress: Callable[[float | None], None] | None = None,
    on_transfer: Callable[[float | None, float | None, float | None], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> list[Path]:
    """Download one or more YouTube video URLs into ``output_dir`` via yt-dlp + FFmpeg."""
    output_dir.mkdir(parents=True, exist_ok=True)
    fmt, merge_fmt, postprocessors = _build_ytdlp_format(profile)
    ffmpeg_path = shutil.which("ffmpeg")

    def _hook(d: dict[str, Any]) -> None:
        if is_cancelled and is_cancelled():
            raise FFmpegExecutionError("CANCELLED", "Job cancelled by user.")
        if d.get("status") == "downloading" and (on_progress or on_transfer):
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            downloaded = d.get("downloaded_bytes") or 0
            pct = round(min(99.0, downloaded / total * 100.0), 1) if total and total > 0 else None
            if on_transfer:
                on_transfer(pct, d.get("speed"), d.get("eta"))
            elif on_progress and pct is not None:
                on_progress(pct)

    ydl_opts: dict[str, Any] = {
        "format": fmt,
        "outtmpl": str(output_dir / "%(title).120B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "progress_hooks": [_hook],
        "postprocessors": postprocessors,
    }
    if merge_fmt:
        ydl_opts["merge_output_format"] = merge_fmt
    if ffmpeg_path:
        ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download(urls)

    ignored_exts = {
        ".part",
        ".ytdl",
        ".tmp",
        ".temp",
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".json",
        ".vtt",
        ".srt",
    }
    return sorted(p for p in output_dir.iterdir() if p.is_file() and p.suffix.lower() not in ignored_exts)
