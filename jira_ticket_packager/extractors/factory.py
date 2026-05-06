from __future__ import annotations

from pathlib import Path
from typing import Optional

from .base import BaseExtractor, ExtractionResult
from .docx_extractor import DocxExtractor
from .email_extractor import EmailExtractor
from .excel_extractor import ExcelExtractor
from .image_extractor import ImageExtractor
from .pdf_extractor import PdfExtractor
from .text_extractor import TextExtractor


class ExtractorFactory:
    def __init__(self, attachments_out_dir: Optional[str | Path] = None, enable_ocr: bool = True, image_mode: str = "ocr"):
        self._extractors: list[BaseExtractor] = [
            PdfExtractor(),
            DocxExtractor(),
            ExcelExtractor(),
            TextExtractor(),
            ImageExtractor(enable_ocr=enable_ocr, mode=image_mode),
            EmailExtractor(attachments_out_dir=attachments_out_dir),
        ]

    def get_for(self, path: str | Path) -> BaseExtractor:
        for ex in self._extractors:
            if ex.supports(path):
                return ex
        return TextExtractor()

    def extract(self, path: str | Path) -> ExtractionResult:
        try:
            ex = self.get_for(path)
            return ex.extract(path)
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "factory", "extraction_status": "error"},
            )
