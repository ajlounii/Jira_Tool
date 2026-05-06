from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from config import Settings, load_settings
from jira_client.client import JiraClient, build_client
from attachments.deduplicator import Deduplicator
from attachments.downloader import AttachmentDownloader, DownloadedFile
from attachments.manifest import ManifestBuilder
from builders.source_builder import SourceBuilder
from builders.package_builder import PackageBuilder
from extractors.factory import ExtractorFactory
from utils.files import ensure_dir
from utils.logging_config import configure_logging
from utils.retention import cleanup_output_dir

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PackageResult:
    ticket_key: str
    output_dir: Path
    ticket_dir: Path
    package_path: Path
    manifest_path: Path
    report_path: Path
    log_path: Path
    report: Dict[str, Any]


def package_ticket(
    ticket_key: str,
    *,
    settings: Optional[Settings] = None,
    client: Optional[JiraClient] = None,
    output_dir: Optional[str | Path] = None,
    log_level: Optional[str] = None,
    enable_ocr: bool = True,
    image_mode: Optional[str] = None,
) -> PackageResult:
    """
    Steps 1–3:
    - Fetch Jira issue + comments
    - Download/dedupe attachments
    - Extract raw text into sources, and write JSON outputs
    """
    load_dotenv()
    settings = settings or load_settings()
    client = client or build_client(settings)

    ticket_key = ticket_key.strip()
    out_dir = Path(output_dir or settings.output_dir)

    # Optional retention cleanup (job scheduling kept for later; this is best-effort on each run)
    try:
        cleanup_output_dir(out_dir, settings.retention_days)
    except Exception:  # noqa: BLE001
        # Never block packaging on cleanup failures
        log.exception("Retention cleanup failed")

    ticket_dir = ensure_dir(out_dir / ticket_key)
    log_path = ticket_dir / "run.log"
    configure_logging(level=(log_level or settings.log_level), log_file=log_path)

    report: Dict[str, Any] = {
        "ticket_key": ticket_key,
        "total_sources": 0,
        "total_attachments_found": 0,
        "total_attachments_downloaded": 0,
        "total_attachments_skipped": 0,
        "errors": [],
    }

    issue: Dict[str, Any]
    try:
        issue = client.get_issue(ticket_key)
    except Exception as e:  # noqa: BLE001
        report["errors"].append({"stage": "get_issue", "error": str(e)})
        # Write minimal outputs so callers always get artifacts
        pb = PackageBuilder(out_dir)
        pkg = {"ticket": {"key": ticket_key}, "sources": [], "attachments_manifest": [], "extraction_report": report}
        pb.write_all(ticket_key, pkg, [], report)
        return PackageResult(
            ticket_key=ticket_key,
            output_dir=out_dir,
            ticket_dir=ticket_dir,
            package_path=ticket_dir / "ticket_raw_package.json",
            manifest_path=ticket_dir / "attachments_manifest.json",
            report_path=ticket_dir / "extraction_report.json",
            log_path=log_path,
            report=report,
        )

    comments: List[Dict[str, Any]] = []
    try:
        comments = client.get_comments(ticket_key)
    except Exception as e:  # noqa: BLE001
        report["errors"].append({"stage": "get_comments", "error": str(e)})

    sources: List[Dict[str, Any]] = []
    sb = SourceBuilder()

    try:
        sources.append(sb.from_description(issue))
    except Exception as e:  # noqa: BLE001
        report["errors"].append({"stage": "build_description", "error": str(e)})

    for c in comments:
        try:
            sources.append(sb.from_comment(c))
        except Exception as e:  # noqa: BLE001
            report["errors"].append({"stage": "build_comment_source", "comment_id": c.get("id"), "error": str(e)})

    all_atts = client.get_attachments_meta(issue)
    report["total_attachments_found"] = len(all_atts)

    dedup = Deduplicator()
    selected_by_name, skipped_superseded = dedup.select_latest_by_filename(all_atts)

    raw_attachments_dir = ensure_dir(ticket_dir / "raw" / "attachments")
    downloader = AttachmentDownloader(client, raw_attachments_dir)
    downloaded: List[DownloadedFile] = downloader.download_all(selected_by_name)
    report["total_attachments_downloaded"] = len([d for d in downloaded if not d.error])

    unique_downloaded, skipped_hash_or_failed = dedup.dedupe_by_sha256(downloaded)
    report["total_attachments_skipped"] = len(skipped_superseded) + len(skipped_hash_or_failed)

    manifest = ManifestBuilder().build(all_atts, downloaded, skipped_superseded, skipped_hash_or_failed)

    extractor_factory = ExtractorFactory(
        attachments_out_dir=raw_attachments_dir,
        enable_ocr=enable_ocr,
        image_mode=(image_mode or settings.image_analysis_mode),
    )

    for d in unique_downloaded:
        meta = d.attachment_meta
        try:
            extraction = extractor_factory.extract(d.local_path)
            sources.append(sb.from_attachment(meta, d, extraction))
        except Exception as e:  # noqa: BLE001
            report["errors"].append(
                {
                    "stage": "extract_attachment",
                    "attachment_id": (meta or {}).get("id"),
                    "filename": (meta or {}).get("filename"),
                    "error": str(e),
                }
            )

    report["total_sources"] = len(sources)

    pkg_builder = PackageBuilder(out_dir)
    package = pkg_builder.build(issue, comments, sources, manifest, report)
    pkg_builder.write_all(ticket_key, package, manifest, report, keep_extracted_txt=settings.keep_extracted_txt)

    if not settings.keep_raw_attachments:
        # Delete raw attachment files after package is written (manifest preserves hashes/paths at time of run)
        for d in downloaded:
            try:
                if d.local_path and d.local_path.exists():
                    d.local_path.unlink(missing_ok=True)
            except Exception:
                continue
        # Best-effort cleanup empty directories
        try:
            (ticket_dir / "raw" / "attachments").rmdir()
        except Exception:
            pass
        try:
            (ticket_dir / "raw").rmdir()
        except Exception:
            pass

    log.info(
        "Wrote package for %s (sources=%s, attachments_found=%s)",
        ticket_key,
        report["total_sources"],
        report["total_attachments_found"],
    )

    return PackageResult(
        ticket_key=ticket_key,
        output_dir=out_dir,
        ticket_dir=ticket_dir,
        package_path=ticket_dir / "ticket_raw_package.json",
        manifest_path=ticket_dir / "attachments_manifest.json",
        report_path=ticket_dir / "extraction_report.json",
        log_path=log_path,
        report=report,
    )

