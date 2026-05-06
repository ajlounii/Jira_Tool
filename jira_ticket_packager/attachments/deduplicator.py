from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from .downloader import DownloadedFile


@dataclass(frozen=True)
class SkippedAttachment:
    attachment_meta: Dict[str, Any]
    reason: str  # "superseded" | "duplicate_hash" | "download_failed"


class Deduplicator:
    def group_similar_filenames(self, attachment_metas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        # Hook for future semantic grouping / versioning rules.
        return attachment_metas

    def select_latest_by_filename(
        self, attachment_metas: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[SkippedAttachment]]:
        latest_by_name: dict[str, Dict[str, Any]] = {}
        skipped: List[SkippedAttachment] = []

        for meta in self.group_similar_filenames(attachment_metas):
            name = str((meta or {}).get("filename") or "").strip()
            if not name:
                name = "__unnamed__"

            if name not in latest_by_name:
                latest_by_name[name] = meta
                continue

            cur = latest_by_name[name]
            cur_created = str((cur or {}).get("created") or "")
            new_created = str((meta or {}).get("created") or "")
            if new_created >= cur_created:
                skipped.append(SkippedAttachment(attachment_meta=cur, reason="superseded"))
                latest_by_name[name] = meta
            else:
                skipped.append(SkippedAttachment(attachment_meta=meta, reason="superseded"))

        selected = list(latest_by_name.values())
        return selected, skipped

    def dedupe_by_sha256(
        self, downloaded: List[DownloadedFile]
    ) -> Tuple[List[DownloadedFile], List[SkippedAttachment]]:
        seen: dict[str, DownloadedFile] = {}
        uniques: List[DownloadedFile] = []
        skipped: List[SkippedAttachment] = []

        for item in downloaded:
            if item.error:
                skipped.append(SkippedAttachment(attachment_meta=item.attachment_meta, reason="download_failed"))
                continue
            h = item.sha256 or ""
            if not h:
                uniques.append(item)
                continue
            if h in seen:
                skipped.append(SkippedAttachment(attachment_meta=item.attachment_meta, reason="duplicate_hash"))
                continue
            seen[h] = item
            uniques.append(item)

        return uniques, skipped
