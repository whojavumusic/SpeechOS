from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict


@dataclass
class Command:
    action: str
    target: str
    confidence: float = 1.0
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
