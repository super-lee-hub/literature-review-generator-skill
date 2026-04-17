from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict


class Stage1FailureKind(str, Enum):
    INPUT = "input"
    TRANSPORT = "transport"
    QUALITY = "quality"
    SCHEMA = "schema"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class StageSubagentPolicy:
    stage_name: str
    max_concurrency: int
    total_attempt_budget: int
    quality_retry_budget: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


DEFAULT_STAGE1_SUBAGENT_POLICY = StageSubagentPolicy(
    stage_name="stage1_analyze",
    max_concurrency=4,
    total_attempt_budget=2,
    quality_retry_budget=1,
)


def classify_stage1_failure(message: str | None) -> Stage1FailureKind:
    text = str(message or "").lower()
    if not text:
        return Stage1FailureKind.UNKNOWN
    if any(token in text for token in ("path", "missing", "not found", "invalid input")):
        return Stage1FailureKind.INPUT
    if any(token in text for token in ("timeout", "network", "transport", "429", "rate limit")):
        return Stage1FailureKind.TRANSPORT
    if any(token in text for token in ("json", "schema", "parse", "serialization")):
        return Stage1FailureKind.SCHEMA
    if any(token in text for token in ("quality", "unsupported", "weak support", "empty summary")):
        return Stage1FailureKind.QUALITY
    return Stage1FailureKind.UNKNOWN
