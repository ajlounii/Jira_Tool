from __future__ import annotations

import email
from email.message import Message
from email.policy import default as default_policy
import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseExtractor, ExtractionResult
from utils.files import ensure_dir, safe_filename, unique_path


class EmailExtractor(BaseExtractor):
    def __init__(self, attachments_out_dir: Optional[str | Path] = None):
        self.attachments_out_dir = Path(attachments_out_dir) if attachments_out_dir else None

    def supports(self, path: str | Path) -> bool:
        p = str(path).lower()
        return p.endswith(".eml") or p.endswith(".msg")

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        if str(p).lower().endswith(".eml"):
            return self._extract_eml(p)
        return self._extract_msg(p)

    def _extract_eml(self, p: Path) -> ExtractionResult:
        try:
            data = p.read_bytes()
            msg = email.message_from_bytes(data, policy=default_policy)
            body, body_type = self._get_body(msg)
            headers = {
                "subject": msg.get("subject"),
                "from": msg.get("from"),
                "to": msg.get("to"),
                "cc": msg.get("cc"),
                "date": msg.get("date"),
                "message_id": msg.get("message-id"),
            }
            attachment_paths = self._save_attachments_eml(p, msg)

            text = []
            text.append(f"Subject: {headers.get('subject') or ''}".strip())
            text.append(f"From: {headers.get('from') or ''}".strip())
            text.append(f"To: {headers.get('to') or ''}".strip())
            if headers.get("cc"):
                text.append(f"Cc: {headers.get('cc')}".strip())
            if headers.get("date"):
                text.append(f"Date: {headers.get('date')}".strip())
            text.append("")
            text.append(f"Body-Type: {body_type}")
            text.append("")
            text.append(body or "")

            out = "\n".join(text).strip()
            status = "ok" if out else "empty"
            return ExtractionResult(
                text=out,
                status=status,
                metadata={
                    "extractor": "email",
                    "email_type": "eml",
                    "headers": headers,
                    "saved_attachments": [str(x) for x in attachment_paths],
                    "extraction_status": status,
                },
            )
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(text="", status="error", error=str(e), metadata={"extractor": "email", "email_type": "eml"})

    def _extract_msg(self, p: Path) -> ExtractionResult:
        try:
            import extract_msg  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"extract-msg not available: {e}",
                metadata={"extractor": "email", "email_type": "msg", "extraction_status": "unsupported"},
            )

        try:
            m = extract_msg.Message(str(p))
            m.process()
            headers = {
                "subject": getattr(m, "subject", None),
                "from": getattr(m, "sender", None),
                "to": getattr(m, "to", None),
                "cc": getattr(m, "cc", None),
                "date": getattr(m, "date", None),
            }
            body = (getattr(m, "body", None) or "").strip()
            saved = self._save_attachments_msg(p, m)

            text = []
            text.append(f"Subject: {headers.get('subject') or ''}".strip())
            text.append(f"From: {headers.get('from') or ''}".strip())
            text.append(f"To: {headers.get('to') or ''}".strip())
            if headers.get("cc"):
                text.append(f"Cc: {headers.get('cc')}".strip())
            if headers.get("date"):
                text.append(f"Date: {headers.get('date')}".strip())
            text.append("")
            text.append(body)
            out = "\n".join(text).strip()
            status = "ok" if out else "empty"

            return ExtractionResult(
                text=out,
                status=status,
                metadata={
                    "extractor": "email",
                    "email_type": "msg",
                    "headers": headers,
                    "saved_attachments": [str(x) for x in saved],
                    "extraction_status": status,
                },
            )
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(text="", status="error", error=str(e), metadata={"extractor": "email", "email_type": "msg"})

    def _get_body(self, msg: Message) -> Tuple[str, str]:
        if msg.is_multipart():
            preferred = msg.get_body(preferencelist=("plain", "html"))
            if preferred:
                return (preferred.get_content() or ""), (preferred.get_content_type() or "")
            # Fallback: join all text/plain parts
            parts: List[str] = []
            for part in msg.walk():
                ctype = part.get_content_type()
                if ctype == "text/plain":
                    try:
                        parts.append(part.get_content() or "")
                    except Exception:
                        continue
            return ("\n\n".join(parts), "text/plain")
        return (msg.get_content() or ""), (msg.get_content_type() or "")

    def _save_attachments_eml(self, email_path: Path, msg: Message) -> List[Path]:
        if not self.attachments_out_dir:
            return []
        out_dir = ensure_dir(self.attachments_out_dir)

        saved: List[Path] = []
        stem = safe_filename(email_path.stem)

        for part in msg.iter_attachments():
            filename = part.get_filename()
            if not filename:
                ext = mimetypes.guess_extension(part.get_content_type() or "") or ""
                filename = f"attachment{ext}"
            filename = safe_filename(filename)
            dest = unique_path(out_dir / f"{stem}__{filename}")
            payload = part.get_payload(decode=True) or b""
            dest.write_bytes(payload)
            saved.append(dest)

        return saved

    def _save_attachments_msg(self, msg_path: Path, m: Any) -> List[Path]:
        if not self.attachments_out_dir:
            return []
        out_dir = ensure_dir(self.attachments_out_dir)

        saved: List[Path] = []
        stem = safe_filename(msg_path.stem)
        atts = getattr(m, "attachments", None) or []
        for a in atts:
            try:
                fname = safe_filename(getattr(a, "longFilename", None) or getattr(a, "shortFilename", None) or "attachment")
                data = getattr(a, "data", None)
                if data is None:
                    continue
                dest = unique_path(out_dir / f"{stem}__{fname}")
                dest.write_bytes(data)
                saved.append(dest)
            except Exception:
                continue
        return saved

