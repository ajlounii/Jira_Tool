from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional


def configure_logging(level: str = "INFO", log_file: Optional[str | Path] = None) -> None:
    lvl = getattr(logging, (level or "INFO").upper(), logging.INFO)

    handlers: list[logging.Handler] = []
    console = logging.StreamHandler()
    console.setLevel(lvl)
    handlers.append(console)

    if log_file:
        p = Path(log_file)
        p.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(p, encoding="utf-8")
        fh.setLevel(lvl)
        handlers.append(fh)

    logging.basicConfig(
        level=lvl,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        handlers=handlers,
    )
