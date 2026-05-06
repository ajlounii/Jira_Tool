from __future__ import annotations

import threading
import time
import os
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import FastAPI
from pydantic import BaseModel, Field
import requests

from packager import package_ticket


app = FastAPI(title="Jira Ticket Packager", version="0.1.0")

_jobs_lock = threading.Lock()
_jobs: Dict[str, Dict[str, Any]] = {}


class PackageRequest(BaseModel):
    ticket: str = Field(..., description="Jira issue key, e.g. SCRUM-5")
    output_dir: Optional[str] = Field(None, description="Override OUTPUT_DIR")
    enable_ocr: bool = Field(True, description="If false, skip image OCR")
    image_mode: Optional[str] = Field(None, description="Image analysis mode: ocr | vision | ui (overrides IMAGE_ANALYSIS_MODE)")
    callback_url: Optional[str] = Field(None, description="If set, upload ticket_raw_package.json to this webhook")
    callback_file_field: str = Field("file", description="multipart field name for the uploaded file")
    callback_timeout_seconds: int = Field(60, description="HTTP timeout for webhook call")


class PackageJobCreated(BaseModel):
    job_id: str


class JobStatus(BaseModel):
    job_id: str
    status: str  # queued | running | completed | failed
    ticket: Optional[str] = None
    created_at: float
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    files: Optional[Dict[str, str]] = None
    extraction_report: Optional[Dict[str, Any]] = None
    callback: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}

def _call_webhook(req: PackageRequest, job_id: str, package_path: str) -> Dict[str, Any]:
    """
    Best-effort webhook call (multipart/form-data file upload).
    Returns a small callback status dict for job status visibility.
    """
    url = (req.callback_url or os.getenv("RAGFLOW_WEBHOOK_URL") or "").strip()
    if not url:
        return {"enabled": False}

    try:
        with open(package_path, "rb") as f:
            files = {req.callback_file_field: ("ticket_raw_package.json", f, "application/json")}
            data = {"ticket": req.ticket, "job_id": job_id}
            r = requests.post(url, files=files, data=data, timeout=req.callback_timeout_seconds)
        return {"enabled": True, "url": url, "http_status": r.status_code, "response_text": r.text[:2000]}
    except Exception as e:  # noqa: BLE001
        return {"enabled": True, "url": url, "error": str(e)}


def _run_job(job_id: str, req: PackageRequest) -> None:
    with _jobs_lock:
        job = _jobs.get(job_id) or {}
        job["status"] = "running"
        job["started_at"] = time.time()
        job["ticket"] = req.ticket
        _jobs[job_id] = job

    try:
        res = package_ticket(
            req.ticket,
            output_dir=req.output_dir,
            enable_ocr=req.enable_ocr,
            image_mode=req.image_mode,
        )
        files = {
            "ticket_raw_package.json": str(res.package_path),
            "attachments_manifest.json": str(res.manifest_path),
            "extraction_report.json": str(res.report_path),
            "run.log": str(res.log_path),
        }

        cb = _call_webhook(req, job_id=job_id, package_path=str(res.package_path))
        with _jobs_lock:
            _jobs[job_id].update(
                {
                    "status": "completed",
                    "ended_at": time.time(),
                    "files": files,
                    "extraction_report": res.report,
                    "callback": cb,
                }
            )
    except Exception as e:  # noqa: BLE001
        with _jobs_lock:
            _jobs[job_id].update({"status": "failed", "ended_at": time.time(), "error": str(e)})


@app.post("/package", response_model=PackageJobCreated)
def package_endpoint(req: PackageRequest) -> PackageJobCreated:
    job_id = str(uuid4())
    with _jobs_lock:
        _jobs[job_id] = {"job_id": job_id, "status": "queued", "created_at": time.time()}

    t = threading.Thread(target=_run_job, args=(job_id, req), daemon=True)
    t.start()
    return PackageJobCreated(job_id=job_id)


@app.get("/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: str) -> JobStatus:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            return JobStatus(job_id=job_id, status="failed", created_at=time.time(), error="job_not_found")
        return JobStatus(**job)

