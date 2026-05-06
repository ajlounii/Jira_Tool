from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    val = raw.strip()
    return val if val else default


@dataclass(frozen=True)
class Settings:
    jira_base_url: str
    jira_email: Optional[str]
    jira_api_token: Optional[str]
    jira_pat: Optional[str]
    jira_project_key: Optional[str]
    output_dir: str
    timeout_seconds: int
    verify_ssl: bool
    log_level: str
    keep_raw_attachments: bool
    keep_extracted_txt: bool
    retention_days: int
    image_analysis_mode: str  # ocr | vision | ui
    openai_base_url: Optional[str]
    openai_api_key: Optional[str]
    openai_model: Optional[str]
    openai_vision_prompt: str
    openai_force_json: bool
    vision_append_to_text: bool


def load_settings() -> Settings:
    jira_base_url = (os.getenv("JIRA_BASE_URL") or "").strip().rstrip("/")
    if not jira_base_url:
        raise ValueError("JIRA_BASE_URL is required (set it in .env or environment variables)")

    jira_email = (os.getenv("JIRA_EMAIL") or "").strip() or None
    jira_api_token = (os.getenv("JIRA_API_TOKEN") or "").strip() or None
    jira_pat = (os.getenv("JIRA_PAT") or "").strip() or None

    jira_project_key = (os.getenv("JIRA_PROJECT_KEY") or "").strip() or None
    output_dir = (os.getenv("OUTPUT_DIR") or "output").strip() or "output"

    timeout_seconds = _env_int("TIMEOUT", 60)
    verify_ssl = _env_bool("VERIFY_SSL", True)
    log_level = (os.getenv("LOG_LEVEL") or "INFO").strip().upper() or "INFO"
    keep_raw_attachments = _env_bool("KEEP_RAW_ATTACHMENTS", True)
    keep_extracted_txt = _env_bool("KEEP_EXTRACTED_TXT", True)
    retention_days = _env_int("RETENTION_DAYS", 0)
    image_analysis_mode = (os.getenv("IMAGE_ANALYSIS_MODE") or "ocr").strip().lower() or "ocr"
    openai_base_url = (os.getenv("OPENAI_BASE_URL") or "").strip() or None
    openai_api_key = (os.getenv("OPENAI_API_KEY") or "").strip() or None
    openai_model = (os.getenv("OPENAI_MODEL") or "").strip() or None
    openai_vision_prompt = _env_str(
        "OPENAI_VISION_PROMPT",
        "Extract structured UI/flow information from this screenshot. "
        "Return JSON only with keys: screens, elements, interactions, notes. "
        "Do not summarize; be faithful to the image.",
    )
    openai_force_json = _env_bool("OPENAI_FORCE_JSON", True)
    vision_append_to_text = _env_bool("VISION_APPEND_TO_TEXT", True)

    if jira_email and not jira_api_token:
        raise ValueError("JIRA_API_TOKEN is required when JIRA_EMAIL is set (Cloud Basic auth).")
    if (not jira_email) and (not jira_pat) and (not jira_api_token):
        raise ValueError("Provide Cloud auth (JIRA_EMAIL + JIRA_API_TOKEN) or Server/DC auth (JIRA_PAT).")

    return Settings(
        jira_base_url=jira_base_url,
        jira_email=jira_email,
        jira_api_token=jira_api_token,
        jira_pat=jira_pat,
        jira_project_key=jira_project_key,
        output_dir=output_dir,
        timeout_seconds=timeout_seconds,
        verify_ssl=verify_ssl,
        log_level=log_level,
        keep_raw_attachments=keep_raw_attachments,
        keep_extracted_txt=keep_extracted_txt,
        retention_days=retention_days,
        image_analysis_mode=image_analysis_mode,
        openai_base_url=openai_base_url,
        openai_api_key=openai_api_key,
        openai_model=openai_model,
        openai_vision_prompt=openai_vision_prompt,
        openai_force_json=openai_force_json,
        vision_append_to_text=vision_append_to_text,
    )
