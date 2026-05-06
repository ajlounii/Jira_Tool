from __future__ import annotations

from typing import Any, Dict, List

from .deduplicator import SkippedAttachment
from .downloader import DownloadedFile


class ManifestBuilder:
    def build(
        self,
        all_attachment_metas: List[Dict[str, Any]],
        downloaded: List[DownloadedFile],
        skipped_superseded: List[SkippedAttachment],
        skipped_other: List[SkippedAttachment],
    ) -> List[Dict[str, Any]]:
        by_id: dict[str, Dict[str, Any]] = {}
        for m in all_attachment_metas:
            aid = str((m or {}).get("id") or "")
            if aid:
                by_id[aid] = m

        downloaded_by_id: dict[str, DownloadedFile] = {}
        for d in downloaded:
            aid = str((d.attachment_meta or {}).get("id") or "")
            if aid:
                downloaded_by_id[aid] = d

        status_by_id: dict[str, Dict[str, Any]] = {}

        def mark(meta: Dict[str, Any], status: str, reason: str | None = None) -> None:
            aid = str((meta or {}).get("id") or "")
            if not aid:
                return
            status_by_id[aid] = {"status": status, "reason": reason}

        for s in skipped_superseded:
            mark(s.attachment_meta, status="skipped", reason=s.reason)
        for s in skipped_other:
            mark(s.attachment_meta, status="skipped", reason=s.reason)

        for meta in all_attachment_metas:
            aid = str((meta or {}).get("id") or "")
            if not aid:
                continue
            d = downloaded_by_id.get(aid)
            if d and not d.error:
                status_by_id.setdefault(aid, {"status": "downloaded", "reason": None})
            elif d and d.error:
                status_by_id.setdefault(aid, {"status": "failed", "reason": d.error})

        manifest: List[Dict[str, Any]] = []
        for meta in all_attachment_metas:
            aid = str((meta or {}).get("id") or "")
            entry = {
                "attachment_id": aid,
                "filename": (meta or {}).get("filename"),
                "created": (meta or {}).get("created"),
                "author": ((meta or {}).get("author") or {}).get("displayName"),
                "mimeType": (meta or {}).get("mimeType"),
                "size": (meta or {}).get("size"),
                "content_url": (meta or {}).get("content"),
            }
            st = status_by_id.get(aid, {"status": "found", "reason": None})
            entry.update(st)
            d = downloaded_by_id.get(aid)
            if d and d.local_path:
                entry["local_path"] = str(d.local_path)
                entry["sha256"] = d.sha256
            manifest.append(entry)

        return manifest
