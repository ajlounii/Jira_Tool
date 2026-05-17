from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from utils.files import ensure_dir


class PackageBuilder:
    def __init__(self, output_dir: str | Path):
        self.output_dir = Path(output_dir)

    def build(
        self,
        issue_json: Dict[str, Any],
        comments: List[Dict[str, Any]],
        sources: List[Dict[str, Any]],
        attachments_manifest: List[Dict[str, Any]],
        extraction_report: Dict[str, Any],
    ) -> Dict[str, Any]:
        fields = issue_json.get("fields") or {}
        names = issue_json.get("names") or {}

        # For LLM-friendly consumption, keep custom fields under human-readable names only.
        custom_fields: Dict[str, Any] = {}
        for k, v in (fields or {}).items():
            if str(k).startswith("customfield_"):
                display = names.get(k)
                if display:
                    custom_fields[str(display)] = v

        ticket = {
            "id": issue_json.get("id") or "",
            "key": issue_json.get("key") or "",
            "summary": fields.get("summary") or "",
            "description": fields.get("description") or "",
            "issue_type": (fields.get("issuetype") or {}).get("name") or "",
            "status": (fields.get("status") or {}).get("name") or "",
            "priority": (fields.get("priority") or {}).get("name") or "",
            "created": fields.get("created") or "",
            "updated": fields.get("updated") or "",
            "reporter": (fields.get("reporter") or {}).get("displayName") or "",
            "assignee": (fields.get("assignee") or {}).get("displayName") or "",
            "labels": fields.get("labels") or [],
            "custom_fields": custom_fields,
        }

        # LLM-friendly package: omit attachments_manifest + extraction_report (kept as separate JSON files)
        return {
            "ticket": ticket,
            "sources": sources,
            "metadata": {"comments_count": len(comments)},
        }

    def write_all(
        self,
        ticket_key: str,
        package: Dict[str, Any],
        attachments_manifest: List[Dict[str, Any]],
        extraction_report: Dict[str, Any],
        *,
        keep_extracted_txt: bool = True,
    ) -> None:
        base = ensure_dir(self.output_dir / ticket_key)
        raw_dir = ensure_dir(base / "raw")
        ensure_dir(raw_dir / "attachments")
        extracted_dir = ensure_dir(base / "extracted")

        # Guardrail: keep the LLM-facing package slim even if upstream code
        # accidentally injects engineering/audit sections.
        pkg_to_write: Dict[str, Any] = {
            k: v for k, v in (package or {}).items() if k not in {"attachments_manifest", "extraction_report"}
        }

        if keep_extracted_txt:
            # Also write plain extracted text per source for easy downstream ingestion
            for src in pkg_to_write.get("sources") or []:
                sid = src.get("source_id") or ""
                txt = src.get("text") or ""
                if not sid:
                    continue
                (extracted_dir / f"{sid}.txt").write_text(txt, encoding="utf-8", errors="replace")

        (base / "ticket_raw_package.json").write_text(
            json.dumps(pkg_to_write, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (base / "attachments_manifest.json").write_text(
            json.dumps(attachments_manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (base / "extraction_report.json").write_text(
            json.dumps(extraction_report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
