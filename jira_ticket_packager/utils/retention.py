from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)


def cleanup_output_dir(output_dir: str | Path, retention_days: int) -> int:
    """
    Delete ticket output folders older than retention_days.
    Safety:
    - only deletes immediate subdirectories of output_dir
    - only deletes dirs that contain ticket_raw_package.json
    """
    if retention_days <= 0:
        return 0

    base = Path(output_dir)
    if not base.exists() or not base.is_dir():
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    deleted = 0

    for child in base.iterdir():
        try:
            if not child.is_dir():
                continue

            marker = child / "ticket_raw_package.json"
            if not marker.exists():
                continue

            mtime = datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)
            if mtime >= cutoff:
                continue

            _rm_tree(child)
            deleted += 1
        except Exception:  # noqa: BLE001
            log.exception("Retention cleanup failed for %s", child)

    return deleted


def _rm_tree(path: Path) -> None:
    # Best-effort recursive delete without external deps.
    for p in sorted(path.rglob("*"), key=lambda x: len(str(x)), reverse=True):
        try:
            if p.is_file() or p.is_symlink():
                p.unlink(missing_ok=True)
            elif p.is_dir():
                p.rmdir()
        except Exception:
            # Try to continue deleting other entries.
            continue
    try:
        path.rmdir()
    except Exception:
        pass

