from __future__ import annotations

from pathlib import Path

from .base import BaseExtractor, ExtractionResult


class TextExtractor(BaseExtractor):
    _EXTS = {".txt", ".csv", ".json", ".xml", ".log", ".md", ".yaml", ".yml"}

    def supports(self, path: str | Path) -> bool:
        return Path(path).suffix.lower() in self._EXTS

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        try:
            data = p.read_bytes()
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(text="", status="error", error=str(e), metadata={"extractor": "text"})

        text = None
        for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except Exception:
                continue

        if text is None:
            try:
                import chardet  # type: ignore

                guess = chardet.detect(data) or {}
                enc = guess.get("encoding") or "utf-8"
                text = data.decode(enc, errors="replace")
                meta = {"extractor": "text", "encoding": enc, "chardet_confidence": guess.get("confidence")}
            except Exception as e:  # noqa: BLE001
                return ExtractionResult(
                    text="",
                    status="error",
                    error=f"Unable to decode text: {e}",
                    metadata={"extractor": "text"},
                )
        else:
            meta = {"extractor": "text", "encoding": "best-effort"}

        out = (text or "").strip()
        status = "ok" if out else "empty"
        meta["extraction_status"] = status
        return ExtractionResult(text=out, status=status, metadata=meta)
