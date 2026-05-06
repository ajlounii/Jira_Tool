from __future__ import annotations

from pathlib import Path

from .base import BaseExtractor, ExtractionResult


class DocxExtractor(BaseExtractor):
    def supports(self, path: str | Path) -> bool:
        p = str(path).lower()
        return p.endswith(".docx")

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        try:
            import docx  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"python-docx not available: {e}",
                metadata={"extractor": "docx", "extraction_status": "unsupported"},
            )

        try:
            d = docx.Document(str(p))
            parts: list[str] = []

            for para in d.paragraphs:
                t = (para.text or "").strip()
                if t:
                    parts.append(t)

            for ti, table in enumerate(d.tables, start=1):
                rows: list[list[str]] = []
                for row in table.rows:
                    rows.append([(cell.text or "").strip().replace("\n", " ") for cell in row.cells])
                if not rows:
                    continue
                parts.append(f"\n\n[Table {ti}]\n")
                col_count = max(len(r) for r in rows)
                header = rows[0] + [""] * (col_count - len(rows[0]))
                parts.append("| " + " | ".join(header) + " |")
                parts.append("| " + " | ".join(["---"] * col_count) + " |")
                for r in rows[1:]:
                    r2 = r + [""] * (col_count - len(r))
                    parts.append("| " + " | ".join(r2) + " |")

            out = "\n".join(parts).strip()
            status = "ok" if out else "empty"
            return ExtractionResult(text=out, status=status, metadata={"extractor": "docx", "extraction_status": status})
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "docx", "extraction_status": "error"},
            )
