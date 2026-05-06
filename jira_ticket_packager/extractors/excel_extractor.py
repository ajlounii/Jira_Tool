from __future__ import annotations

from pathlib import Path

from .base import BaseExtractor, ExtractionResult


class ExcelExtractor(BaseExtractor):
    def supports(self, path: str | Path) -> bool:
        return str(path).lower().endswith(".xlsx")

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        try:
            from openpyxl import load_workbook  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"openpyxl not available: {e}",
                metadata={"extractor": "xlsx", "extraction_status": "unsupported"},
            )

        try:
            wb = load_workbook(filename=str(p), data_only=True, read_only=True)
            parts: list[str] = []
            sheet_names = list(wb.sheetnames)
            parts.append("Sheets: " + ", ".join(sheet_names))

            for sname in sheet_names:
                ws = wb[sname]
                parts.append(f"\n\n## Sheet: {sname}\n")
                max_rows = min(ws.max_row or 0, 2000)
                max_cols = min(ws.max_column or 0, 50)

                if max_rows == 0 or max_cols == 0:
                    parts.append("(empty sheet)")
                    continue

                # Read first N rows/cols; represent as markdown table (best effort)
                rows: list[list[str]] = []
                for r in range(1, max_rows + 1):
                    row_vals: list[str] = []
                    for c in range(1, max_cols + 1):
                        v = ws.cell(row=r, column=c).value
                        if v is None:
                            row_vals.append("")
                        else:
                            row_vals.append(str(v).replace("\n", " ").strip())
                    rows.append(row_vals)

                header = rows[0]
                parts.append("| " + " | ".join(header) + " |")
                parts.append("| " + " | ".join(["---"] * len(header)) + " |")
                for rr in rows[1:]:
                    parts.append("| " + " | ".join(rr) + " |")

            out = "\n".join(parts).strip()
            status = "ok" if out else "empty"
            return ExtractionResult(
                text=out,
                status=status,
                metadata={"extractor": "xlsx", "sheet_count": len(sheet_names), "extraction_status": status},
            )
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "xlsx", "extraction_status": "error"},
            )
