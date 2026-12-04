"""Pure, side-effect-free core logic for the YouTube downloader.

Everything here is unit-testable without network, filesystem, or Flask
dependencies. app.py keeps the side effects (HTTP, downloads, threading)
and imports the helpers from this module.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

VIDEO_EXTENSIONS = (".mp4", ".m4a", ".webm", ".mkv", ".avi", ".mov", ".flv", ".wmv", ".3gp")
AUDIO_EXTENSIONS = (".mp3", ".m4a")
ALLOWED_KINDS = ("mp4", "mp3")
ALLOWED_RESOLUTIONS = ("best", "2160", "1440", "1080", "720", "480", "360", "240", "144")

# URLs the downloader will accept. Only http(s) is allowed and the host
# must contain a dot to reject things like "http://localhost".
_URL_RE = re.compile(r"^https?://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/.*)?$", re.IGNORECASE)


def validate_url(url: Any) -> Optional[str]:
    """Return a cleaned URL string, or None if the input is not a valid http(s) URL."""
    if not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned or len(cleaned) > 2048:
        return None
    if not _URL_RE.match(cleaned):
        return None
    return cleaned


def validate_kind(kind: Any) -> str:
    """Return a safe download kind; defaults to 'mp4'."""
    return kind if kind in ALLOWED_KINDS else "mp4"


def validate_resolution(resolution: Any) -> Optional[str]:
    """Return the resolution if it is a supported value, else 'best' (None means any)."""
    if resolution is None:
        return None
    if isinstance(resolution, str) and resolution.strip().lower() in ALLOWED_RESOLUTIONS:
        r = resolution.strip().lower()
        return None if r == "best" else r
    return None


def validate_selection_ids(selection_ids: Any, max_items: int = 200) -> List[int]:
    """Parse and validate playlist selection ids.

    Accepts a list of ints or numeric strings. Returns a de-duplicated,
    sorted list of positive indices, or an empty list when the input is
    unusable (which means 'whole playlist').
    """
    if not isinstance(selection_ids, (list, tuple)):
        return []
    result: List[int] = []
    seen = set()
    for raw in selection_ids:
        if len(result) >= max_items:
            break
        try:
            value = int(str(raw).strip())
        except (ValueError, TypeError):
            continue
        if value < 0:
            value = 0
        # The frontend sends 0-based ids; yt-dlp wants 1-based playlist indices.
        value += 1
        if value not in seen:
            seen.add(value)
            result.append(value)
    return sorted(result)


def sanitize_filename(filename: str) -> str:
    """Remove or replace characters that are problematic in filenames."""
    if not filename:
        return "video"
    invalid_chars = '<>:"/\\|?*#!'
    for char in invalid_chars:
        filename = filename.replace(char, "_")
    # Keep basic Latin, numbers, and common punctuation; drop emoji etc.
    filename = re.sub(r"[^\w\s\-_\.\(\)\[\]]", "_", filename)
    filename = re.sub(r"_+", "_", filename)
    filename = filename.strip("_.")
    if not filename:
        filename = "video"
    if len(filename) > 200:
        filename = filename[:200]
    return filename


def get_format_selector(kind: str, resolution: Optional[str] = None) -> str:
    """Build a yt-dlp format selector string."""
    if kind == "mp3":
        return "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio/best"

    max_h = None
    if resolution:
        digits = "".join(ch for ch in resolution if ch.isdigit())
        max_h = digits if digits else None

    if max_h:
        return (
            f"best[height<={max_h}]/"
            f"best[height<={max_h}][ext=mp4]/"
            f"bestvideo[height<={max_h}]+bestaudio/"
            f"worst[height<={max_h}]/"
            f"worst"
        )

    return (
        "best/"
        "best[ext=mp4]/"
        "bestvideo+bestaudio/"
        "worst"
    )


def is_final_file(name: str, is_file: bool = True) -> bool:
    """Decide whether a produced file should be offered for download."""
    if not is_file:
        return False
    n = name.lower()
    if n.endswith((".part", ".ytdl", ".tmp", ".temp")):
        return False
    if ".part." in n or ".ytdl." in n or ".tmp." in n or ".temp." in n:
        return False
    if n.endswith((".jpg", ".jpeg", ".png", ".webp", ".json", ".vtt", ".srt", ".txt")):
        return False
    return n.endswith(VIDEO_EXTENSIONS + AUDIO_EXTENSIONS)


def pick_preferred_files(paths: List[str], kind: str) -> List[str]:
    """Prefer common video containers when downloading video; otherwise pass through."""
    if kind != "mp4":
        return list(paths)
    preferred = [".mp4", ".webm", ".mkv", ".avi", ".mov"]
    preferred_files = [p for p in paths if any(p.lower().endswith(ext) for ext in preferred)]
    return preferred_files if preferred_files else list(paths)


def extract_video_id(url: str) -> Optional[str]:
    """Extract a YouTube video id from common URL shapes; None if not a video URL."""
    patterns = [
        r"(?:v=|\/videos\/|embed\/|youtu\.be\/|\/v\/|\/e\/|shorts\/)([0-9A-Za-z_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def summarize_job(job: Dict[str, Any]) -> Dict[str, Any]:
    """Build the JSON-serializable progress payload for a job record."""
    items = []
    for k, v in sorted((job.get("items") or {}).items(), key=lambda kv: kv[0]):
        items.append({
            "index": k,
            "title": v.get("title"),
            "progress": v.get("progress"),
            "status": v.get("status"),
            "filename": v.get("filename"),
        })
    return {
        "status": job.get("status", "unknown"),
        "progress": job.get("progress", 0),
        "filename": job.get("filename"),
        "eta": job.get("eta"),
        "speed": job.get("speed"),
        "current_video": job.get("current_video"),
        "total_videos": job.get("total_videos"),
        "download_url": job.get("download_url"),
        "qr": job.get("qr"),
        "items": items,
        "error": job.get("error"),
    }
