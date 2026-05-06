from __future__ import annotations

import argparse
import logging
from pathlib import Path
from packager import package_ticket


log = logging.getLogger(__name__)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Jira Ticket Packager (ETL Steps 1–3)")
    p.add_argument("--ticket", required=True, help="Jira issue key, e.g. BT-86777")
    p.add_argument("--output-dir", default=None, help="Override OUTPUT_DIR env var")
    p.add_argument("--log-level", default=None, help="Override LOG_LEVEL env var (DEBUG/INFO/...)")
    p.add_argument("--no-ocr", action="store_true", help="Disable OCR for images")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    ticket_key = args.ticket.strip()
    res = package_ticket(
        ticket_key,
        output_dir=args.output_dir,
        log_level=args.log_level,
        enable_ocr=(not args.no_ocr),
    )
    return 0 if not res.report.get("errors") else 2


if __name__ == "__main__":
    raise SystemExit(main())

