from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from attachments.downloader import DownloadedFile
from extractors.base import ExtractionResult


@dataclass
class SourceBuilder:
    _counter: int = 0

    def _next_id(self) -> str:
        self._counter += 1
        return f"SRC_{self._counter:03d}"

    def from_description(self, issue_json: Dict[str, Any]) -> Dict[str, Any]:
        fields = issue_json.get("fields") or {}
        rendered = issue_json.get("renderedFields") or {}
        source_id = self._next_id()
        return {
            "source_id": source_id,
            "source_type": "jira_description",
            "title": "Jira Description",
            "created": fields.get("created") or "",
            "updated": fields.get("updated") or "",
            "author": (fields.get("reporter") or {}).get("displayName") or "",
            "text": fields.get("description") or "",
            "metadata": {
                "rendered_html": rendered.get("description"),
            },
        }

    def from_comment(self, comment: Dict[str, Any]) -> Dict[str, Any]:
        source_id = self._next_id()
        author = (comment.get("author") or {}).get("displayName") or ""
        return {
            "source_id": source_id,
            "source_type": "jira_comment",
            "title": f"Comment by {author}".strip(),
            "created": comment.get("created") or "",
            "updated": comment.get("updated") or "",
            "author": author,
            "text": comment.get("body") or "",
            "metadata": {"comment_id": comment.get("id") or ""},
        }

    def from_attachment(
        self,
        attachment_meta: Dict[str, Any],
        downloaded: Optional[DownloadedFile],
        extraction: ExtractionResult,
    ) -> Dict[str, Any]:
        source_id = self._next_id()
        filename = (attachment_meta or {}).get("filename") or ""
        file_type = Path(str(filename)).suffix.lower().lstrip(".") or ""

        # Keep source metadata minimal for LLM consumption.
        # Engineering/audit details (URLs, local paths, hashes, dedupe reasons) are written to attachments_manifest.json.
        md = {
            "attachment_id": (attachment_meta or {}).get("id") or "",
            "extraction_status": extraction.status,
            "extraction_error": extraction.error,
        }
        # Keep only extraction-specific metadata that adds context (e.g., page_count, vision output)
        for k in (
            "page_count",
            "vision_status",
            "vision",
            "vision_summary",
            "ui_pipeline_status",
            "ui_pipeline_error",
        ):
            if k in (extraction.metadata or {}):
                md[k] = (extraction.metadata or {}).get(k)

        return {
            "source_id": source_id,
            "source_type": "attachment",
            "title": filename,
            "filename": filename,
            "file_type": file_type,
            "created": (attachment_meta or {}).get("created") or "",
            "updated": "",
            "author": ((attachment_meta or {}).get("author") or {}).get("displayName") or "",
            "text": extraction.text or "",
            "metadata": md,
        }
