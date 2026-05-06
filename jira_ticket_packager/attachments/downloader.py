from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from utils.files import safe_filename, unique_path, ensure_dir
from utils.hashing import sha256_file
from jira_client.client import JiraClient

log = logging.getLogger(__name__)


@dataclass
class DownloadedFile:
    attachment_meta: Dict[str, Any]
    local_path: Path
    sha256: Optional[str] = None
    error: Optional[str] = None


class AttachmentDownloader:
    def __init__(self, client: JiraClient, dest_dir: str | Path):
        self.client = client
        self.dest_dir = ensure_dir(dest_dir)

    def download_all(self, attachment_metas: List[Dict[str, Any]]) -> List[DownloadedFile]:
        results: List[DownloadedFile] = []

        for meta in attachment_metas:
            filename = safe_filename(str((meta or {}).get("filename") or "attachment"))
            dest = unique_path(self.dest_dir / filename)
            rec = DownloadedFile(attachment_meta=meta, local_path=dest)
            try:
                self.client.download_attachment(meta, dest)
                rec.sha256 = sha256_file(dest)
            except Exception as e:  # noqa: BLE001
                rec.error = str(e)
                log.exception("Failed downloading attachment filename=%s", filename)
            results.append(rec)

        return results
