"""Render findings as a Markdown review report."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

import pandas as pd

from .models import Finding, Severity


def summarise(df: pd.DataFrame, findings: list[Finding]) -> dict:
    by_sev = Counter(f.severity.value for f in findings)
    flagged_items = {ref.strip() for f in findings if f.item_ref for ref in f.item_ref.split(",")}
    flagged_value = df.loc[df["item"].isin(flagged_items), "amount"].sum(skipna=True)
    total = df["amount"].sum(skipna=True)
    return {
        "line_items": len(df),
        "tender_total": round(float(total), 2),
        "findings": len(findings),
        "high": by_sev.get("high", 0),
        "medium": by_sev.get("medium", 0),
        "low": by_sev.get("low", 0),
        "flagged_value": round(float(flagged_value), 2),
        "flagged_share": round(float(flagged_value / total), 3) if total else 0.0,
    }


def _escape(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(
    df: pd.DataFrame,
    findings: list[Finding],
    title: str = "Tender Review Report",
    source: str = "",
    clarification_engine: str = "template",
    decisions: dict[str, dict] | None = None,
) -> str:
    decisions = decisions or {}
    s = summarise(df, findings)
    lines = [
        f"# {title}",
        "",
        f"Generated {datetime.now(timezone.utc).date().isoformat()}" + (f" from `{source}`" if source else ""),
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Line items | {s['line_items']} |",
        f"| Tender total | {s['tender_total']:,.2f} |",
        f"| Findings | {s['findings']} (high {s['high']}, medium {s['medium']}, low {s['low']}) |",
        f"| Value on flagged lines | {s['flagged_value']:,.2f} ({s['flagged_share']:.0%} of total) |",
        "",
        "## Findings",
        "",
        "| ID | Severity | Item | Check | Finding | Decision |",
        "|---|---|---|---|---|---|",
    ]
    for f in findings:
        decision = decisions.get(f.finding_id, {}).get("decision", "pending")
        lines.append(
            f"| {f.finding_id} | {f.severity.value} | {_escape(f.item_ref or '')} | {f.check} | {_escape(f.message)} | {decision} |"
        )

    open_findings = [f for f in findings if decisions.get(f.finding_id, {}).get("decision") != "reject"]
    lines += ["", f"## Clarification questions for the bidder ({clarification_engine})", ""]
    for i, f in enumerate(open_findings, start=1):
        lines.append(f"{i}. **{f.finding_id}** {f.clarification or f.message}")
    if not open_findings:
        lines.append("No open findings.")

    lines += [
        "",
        "---",
        (
            "Findings are suggestions from automated checks. A reviewer accepts or rejects each one, "
            "and decisions are recorded in a hash-chained audit log."
        ),
    ]
    return "\n".join(lines) + "\n"


SEVERITY_ORDER = [s.value for s in Severity]
