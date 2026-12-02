"""Core data structures shared across the package."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """How urgently a reviewer should look at a finding."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def rank(self) -> int:
        return {"high": 0, "medium": 1, "low": 2}[self.value]


@dataclass
class Finding:
    """One issue raised against a Schedule of Prices.

    A finding is a suggestion, not a verdict: a human reviewer accepts or
    rejects it, and that decision is recorded in the audit log.
    """

    finding_id: str
    check: str
    severity: Severity
    item_ref: str | None
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)
    clarification: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Finding:
        data = dict(data)
        data["severity"] = Severity(data["severity"])
        return cls(**data)
