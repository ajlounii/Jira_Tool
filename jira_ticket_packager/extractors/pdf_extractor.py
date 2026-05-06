from __future__ import annotations

from pathlib import Path

from .base import BaseExtractor, ExtractionResult


class PdfExtractor(BaseExtractor):
    def supports(self, path: str | Path) -> bool:
        return str(path).lower().endswith(".pdf")

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        try:
            from pypdf import PdfReader  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"pypdf not available: {e}",
                metadata={"extractor": "pdf", "extraction_status": "unsupported"},
            )

        try:
            reader = PdfReader(str(p))
            texts: list[str] = []
            for page in reader.pages:
                t = page.extract_text() or ""
                if t:
                    texts.append(t)
            out = "\n\n".join(texts).strip()
            status = "ok" if out else "empty"
            return ExtractionResult(
                text=out,
                status=status,
                metadata={"extractor": "pdf", "page_count": len(reader.pages), "extraction_status": status},
            )
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "pdf", "extraction_status": "error"},
            )
