from __future__ import annotations

from pathlib import Path
import os

from .base import BaseExtractor, ExtractionResult
from config import load_settings
from utils.openai_vision import OpenAIVisionConfig, analyze_image_with_openai_compatible


class ImageExtractor(BaseExtractor):
    _EXTS = {".png", ".jpg", ".jpeg"}

    def __init__(self, enable_ocr: bool = True, mode: str = "ocr"):
        self.enable_ocr = enable_ocr
        self.mode = (mode or "ocr").lower()

    def supports(self, path: str | Path) -> bool:
        return Path(path).suffix.lower() in self._EXTS

    def extract(self, path: str | Path) -> ExtractionResult:
        p = Path(path)
        if not self.enable_ocr:
            return ExtractionResult(
                text="",
                status="unsupported",
                metadata={"extractor": "image", "extraction_status": "unsupported", "reason": "ocr_disabled"},
            )

        # Step 3: OCR + vision model (optional)
        if self.mode == "vision":
            return self._extract_with_vision(p)
        if self.mode == "ui":
            return self._extract_ui_pipeline_placeholder(p)

        try:
            from PIL import Image  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"Pillow not available: {e}",
                metadata={"extractor": "image", "extraction_status": "unsupported"},
            )

        try:
            import pytesseract  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"pytesseract not available: {e}",
                metadata={"extractor": "image", "extraction_status": "unsupported"},
            )

        try:
            tcmd = (os.getenv("TESSERACT_CMD") or "").strip()
            if tcmd:
                pytesseract.pytesseract.tesseract_cmd = tcmd
            elif Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").exists():
                pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

            with Image.open(str(p)) as img:
                try:
                    txt = pytesseract.image_to_string(img) or ""
                except Exception as e:  # noqa: BLE001
                    # Typical case: Tesseract binary not installed or not on PATH.
                    return ExtractionResult(
                        text="",
                        status="unsupported",
                        error=str(e),
                        metadata={"extractor": "image", "extraction_status": "unsupported"},
                    )
            out = txt.strip()
            status = "ok" if out else "empty"
            return ExtractionResult(text=out, status=status, metadata={"extractor": "image", "extraction_status": status})
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "image", "extraction_status": "error"},
            )

    def _extract_with_vision(self, p: Path) -> ExtractionResult:
        # Always do OCR first (cheap, deterministic), then attach optional vision output.
        ocr = self._extract_ocr(p)

        try:
            settings = load_settings()
            if not (settings.openai_base_url and settings.openai_api_key and settings.openai_model):
                ocr.metadata.update(
                    {
                        "vision_status": "unsupported",
                        "vision_error": "OPENAI_BASE_URL/OPENAI_API_KEY/OPENAI_MODEL not configured",
                    }
                )
                return ocr

            cfg = OpenAIVisionConfig(
                base_url=settings.openai_base_url,
                api_key=settings.openai_api_key,
                model=settings.openai_model,
                force_json=settings.openai_force_json,
            )
            vision = analyze_image_with_openai_compatible(p, config=cfg, prompt=settings.openai_vision_prompt)
            ocr.metadata.update(
                {
                    "vision_status": "ok",
                    "vision": vision,
                    "vision_summary": _vision_summary(vision),
                }
            )
            if settings.vision_append_to_text:
                ocr.text = _append_vision_to_text(ocr.text, vision)
            return ocr
        except Exception as e:  # noqa: BLE001
            ocr.metadata.update({"vision_status": "error", "vision_error": str(e)})
            return ocr

    def _extract_ui_pipeline_placeholder(self, p: Path) -> ExtractionResult:
        # Step 2 will be implemented after Step 3 validation.
        ocr = self._extract_ocr(p)
        ocr.metadata.update(
            {
                "ui_pipeline_status": "unsupported",
                "ui_pipeline_error": "UI pipeline not implemented yet (mode=ui placeholder)",
            }
        )
        return ocr

    def _extract_ocr(self, p: Path) -> ExtractionResult:
        try:
            from PIL import Image  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"Pillow not available: {e}",
                metadata={"extractor": "image", "extraction_status": "unsupported"},
            )

        try:
            import pytesseract  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="unsupported",
                error=f"pytesseract not available: {e}",
                metadata={"extractor": "image", "extraction_status": "unsupported"},
            )

        try:
            tcmd = (os.getenv("TESSERACT_CMD") or "").strip()
            if tcmd:
                pytesseract.pytesseract.tesseract_cmd = tcmd
            elif Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").exists():
                pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

            with Image.open(str(p)) as img:
                try:
                    txt = pytesseract.image_to_string(img) or ""
                except Exception as e:  # noqa: BLE001
                    return ExtractionResult(
                        text="",
                        status="unsupported",
                        error=str(e),
                        metadata={"extractor": "image", "extraction_status": "unsupported"},
                    )
            out = txt.strip()
            status = "ok" if out else "empty"
            return ExtractionResult(text=out, status=status, metadata={"extractor": "image", "extraction_status": status})
        except Exception as e:  # noqa: BLE001
            return ExtractionResult(
                text="",
                status="error",
                error=str(e),
                metadata={"extractor": "image", "extraction_status": "error"},
            )


def _append_vision_to_text(ocr_text: str, vision: dict) -> str:
    import json

    base = (ocr_text or "").strip()
    vision_str = ""
    try:
        if isinstance(vision, dict):
            vision_str = json.dumps(vision, ensure_ascii=False, indent=2)
        else:
            vision_str = str(vision)
    except Exception:
        vision_str = str(vision)

    if base:
        return base + "\n\n[vision_output]\n" + vision_str
    return "[vision_output]\n" + vision_str


def _vision_summary(vision: object) -> str:
    """
    Deterministic, no-extra-LLM summary derived from the vision JSON.
    This is meant to be a quick hint for downstream agents, not a replacement
    for the structured `vision` payload.
    """
    try:
        if not isinstance(vision, dict):
            return ""
        data = vision.get("data")
        if not isinstance(data, dict):
            return ""

        screens = data.get("screens")
        if not isinstance(screens, list):
            screens = []

        names: list[str] = []
        total_elements = 0
        total_interactions = 0
        notes_bits: list[str] = []

        for s in screens:
            if not isinstance(s, dict):
                continue
            nm = s.get("name")
            if isinstance(nm, str) and nm.strip():
                names.append(nm.strip())
            els = s.get("elements")
            if isinstance(els, list):
                total_elements += len(els)
            inter = s.get("interactions")
            if isinstance(inter, list):
                total_interactions += len(inter)
            n = s.get("notes")
            if isinstance(n, str) and n.strip():
                notes_bits.append(n.strip())

        parts: list[str] = []
        if names:
            parts.append("screens=" + ", ".join(names[:10]))
        parts.append(f"elements={total_elements}")
        parts.append(f"interactions={total_interactions}")
        if notes_bits:
            parts.append("notes=" + " | ".join(notes_bits[:3]))
        return "; ".join([p for p in parts if p])
    except Exception:
        return ""
