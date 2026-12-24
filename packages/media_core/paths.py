"""Safe filename sanitization and realpath containment helpers."""

from __future__ import annotations

import os
import re
from pathlib import Path


def sanitize_filename(filename: str, default: str = "media") -> str:
    """Sanitize a user-supplied filename to a safe basename without path separators."""
    if not filename:
        return default
    base = os.path.basename(filename.strip())
    for char in '<>:"/\\|?*#!':
        base = base.replace(char, "_")
    base = re.sub(r"[^\w\s\-_\.\(\)\[\]]", "_", base)
    base = re.sub(r"_+", "_", base).strip("_.")
    if not base or base in (".", ".."):
        return default
    return base[:200]


def ensure_contained_path(root: Path, *parts: str) -> Path:
    """Resolve a path under ``root``, rejecting traversal and symlinks."""
    resolved_root = root.resolve()
    candidate = root.joinpath(*parts)
    if candidate.is_symlink():
        raise ValueError("Symlinks are not permitted in media storage.")
    resolved_candidate = candidate.resolve()
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Path escapes storage root.") from exc
    return resolved_candidate
