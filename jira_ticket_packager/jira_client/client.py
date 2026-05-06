from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class JiraAuth:
    mode: str  # "basic" | "bearer"
    header_value: str


def _build_auth(settings: Settings) -> JiraAuth:
    if settings.jira_email:
        token = settings.jira_api_token or ""
        raw = f"{settings.jira_email}:{token}".encode("utf-8")
        b64 = base64.b64encode(raw).decode("ascii")
        return JiraAuth(mode="basic", header_value=f"Basic {b64}")
    pat = settings.jira_pat or settings.jira_api_token or ""
    return JiraAuth(mode="bearer", header_value=f"Bearer {pat}")


class JiraClient:
    def __init__(self, base_url: str, auth: JiraAuth, session: requests.Session, timeout_seconds: int, verify_ssl: bool):
        self.base_url = base_url.rstrip("/")
        self.auth = auth
        self.session = session
        self.timeout_seconds = timeout_seconds
        self.verify_ssl = verify_ssl

    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return urljoin(self.base_url + "/", path.lstrip("/"))

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": self.auth.header_value,
            "Accept": "application/json",
        }

    def get_issue(self, key: str) -> Dict[str, Any]:
        url = self._url(f"/rest/api/2/issue/{key}")
        params = {"fields": "*all", "expand": "renderedFields,names"}
        r = self.session.get(url, headers=self._headers(), params=params, timeout=self.timeout_seconds, verify=self.verify_ssl)
        r.raise_for_status()
        return r.json()

    def get_comments(self, key: str) -> List[Dict[str, Any]]:
        url = self._url(f"/rest/api/2/issue/{key}/comment")
        start_at = 0
        max_results = 100
        comments: List[Dict[str, Any]] = []
        while True:
            params = {"startAt": start_at, "maxResults": max_results}
            r = self.session.get(url, headers=self._headers(), params=params, timeout=self.timeout_seconds, verify=self.verify_ssl)
            r.raise_for_status()
            payload = r.json() or {}
            items = payload.get("comments") or []
            comments.extend(items)
            total = payload.get("total", len(comments))
            start_at = payload.get("startAt", start_at) + payload.get("maxResults", max_results)
            if len(comments) >= total:
                break
        return comments

    def get_attachments_meta(self, issue_json: Dict[str, Any]) -> List[Dict[str, Any]]:
        fields = issue_json.get("fields") or {}
        atts = fields.get("attachment") or []
        if not isinstance(atts, list):
            return []
        return atts

    def download_attachment(self, attachment_meta: Dict[str, Any], dest_path: str | Path) -> Path:
        content_url = (attachment_meta or {}).get("content") or ""
        if not content_url:
            raise ValueError("Attachment metadata missing 'content' URL")

        p = Path(dest_path)
        p.parent.mkdir(parents=True, exist_ok=True)

        with self.session.get(
            content_url,
            headers={"Authorization": self.auth.header_value, "Accept": "*/*"},
            stream=True,
            timeout=self.timeout_seconds,
            verify=self.verify_ssl,
            allow_redirects=True,
        ) as r:
            r.raise_for_status()
            with p.open("wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

        return p


def build_client(settings: Settings) -> JiraClient:
    auth = _build_auth(settings)
    s = requests.Session()
    s.headers.update({"User-Agent": "jira-ticket-packager/1.0"})

    retry = Retry(
        total=5,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    log.debug("Jira auth mode=%s", auth.mode)
    return JiraClient(
        base_url=settings.jira_base_url,
        auth=auth,
        session=s,
        timeout_seconds=settings.timeout_seconds,
        verify_ssl=settings.verify_ssl,
    )
