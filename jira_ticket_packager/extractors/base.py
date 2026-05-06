from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict


@dataclass
class ExtractionResult:
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    status: str = "ok"  # ok | empty | unsupported | error
    error: str | None = None


class BaseExtractor(ABC):
    @abstractmethod
    def supports(self, path: str | Path) -> bool: ...

    @abstractmethod
    def extract(self, path: str | Path) -> ExtractionResult: ...
