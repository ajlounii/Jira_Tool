from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import requests


@dataclass(frozen=True)
class OpenAIVisionConfig:
    base_url: str
    api_key: str
    model: str
    timeout_seconds: int = 120
    force_json: bool = True


def analyze_image_with_openai_compatible(
    image_path: str | Path,
    *,
    config: OpenAIVisionConfig,
    prompt: str,
) -> Dict[str, Any]:
    """
    Calls an OpenAI-compatible /v1/chat/completions endpoint with an image and prompt.
    Returns parsed JSON if the model returns JSON, otherwise returns a dict with raw content.
    """
    p = Path(image_path)
    data = p.read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    mime = _guess_mime(p)

    url = config.base_url.rstrip("/") + "/v1/chat/completions"
    headers = {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}

    payload: Dict[str, Any] = {
        "model": config.model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0,
    }
    if config.force_json:
        # OpenAI-compatible servers may or may not support this; safe to include.
        payload["response_format"] = {"type": "json_object"}

    r = requests.post(url, headers=headers, json=payload, timeout=config.timeout_seconds)
    r.raise_for_status()
    j = r.json()
    content = (((j.get("choices") or [{}])[0]).get("message") or {}).get("content")
    if isinstance(content, dict):
        return {"type": "json", "data": content}
    if not isinstance(content, str):
        return {"type": "unknown", "data": j}

    # Best-effort: if content is JSON string, parse it.
    parsed = _try_parse_json(content)
    if parsed is not None:
        return {"type": "json", "data": parsed}
    return {"type": "text", "data": content}


def _guess_mime(p: Path) -> str:
    ext = p.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if ext == ".png":
        return "image/png"
    return "application/octet-stream"


def _try_parse_json(s: str) -> Optional[Dict[str, Any]]:
    import json

    ss = s.strip()
    if not (ss.startswith("{") and ss.endswith("}")):
        return None
    try:
        obj = json.loads(ss)
        if isinstance(obj, dict):
            return obj
        return {"value": obj}
    except Exception:
        return None

