"""Append-only, hash-chained log of reviewer decisions.

The tool suggests; the reviewer decides; the log records the decision. Each
entry stores the hash of the previous one, so editing or deleting an old entry
breaks the chain and `verify()` reports where.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64
VALID_DECISIONS = {"accept", "reject"}


def _hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open() as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def record(self, finding_id: str, decision: str, reviewer: str, comment: str = "") -> dict:
        decision = decision.lower()
        if decision not in VALID_DECISIONS:
            raise ValueError(f"Decision must be one of {sorted(VALID_DECISIONS)}")
        if not reviewer.strip():
            raise ValueError("A reviewer name is required")

        previous = self.entries()
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "finding_id": finding_id,
            "decision": decision,
            "reviewer": reviewer.strip(),
            "comment": comment.strip(),
            "prev_hash": previous[-1]["hash"] if previous else GENESIS,
        }
        entry["hash"] = _hash(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")
        return entry

    def latest_decisions(self) -> dict[str, dict]:
        """Most recent decision per finding (a reviewer may change their mind)."""
        return {e["finding_id"]: e for e in self.entries()}

    def verify(self) -> tuple[bool, str]:
        prev = GENESIS
        for i, entry in enumerate(self.entries(), start=1):
            if entry.get("prev_hash") != prev:
                return False, f"Chain broken at entry {i}: previous hash does not match"
            if _hash(entry) != entry.get("hash"):
                return False, f"Entry {i} was modified after it was written"
            prev = entry["hash"]
        return True, "Audit log intact"
