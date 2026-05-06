from __future__ import annotations

from pathlib import Path
import re


_INVALID_WINDOWS_CHARS = re.compile(r'[<>:"/\\\\|?*]+')


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def safe_filename(name: str, replacement: str = "_") -> str:
    cleaned = (name or "").strip()
    cleaned = cleaned.replace("\x00", "")
    cleaned = _INVALID_WINDOWS_CHARS.sub(replacement, cleaned)
    cleaned = cleaned.rstrip(". ")
    if not cleaned:
        return "file"
    return cleaned


def unique_path(path: str | Path) -> Path:
    p = Path(path)
    if not p.exists():
        return p

    stem = p.stem
    suffix = p.suffix
    parent = p.parent
    i = 1
    while True:
        candidate = parent / f"{stem}__{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1
