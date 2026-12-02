"""Turn rule-based findings into clarification questions for the bidder.

If ANTHROPIC_API_KEY is set, Claude drafts one clarification question per
finding. Without a key the tool still works: a template writes the questions,
so the pipeline never depends on the model being available.
"""

from __future__ import annotations

import json
import os
import re

from .models import Finding

DEFAULT_MODEL = os.environ.get("TENDER_COPILOT_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = (
    "You are a senior contracts engineer reviewing a contractor's Schedule of Prices "
    "for a pipeline construction tender. For each finding you receive, write one short, "
    "neutral clarification question the client can send to the bidder. Do not accuse "
    "the bidder, do not invent numbers, and only use the evidence given. Reply with a "
    "JSON list of objects with keys 'finding_id' and 'clarification'."
)

TEMPLATES = {
    "arithmetic": "Please confirm the amount for item {item}: quantity x rate gives {expected:,.2f}, but {stated:,.2f} is stated.",
    "missing_value": "Item {item} is not fully priced. Please confirm whether it is included elsewhere or provide the missing rate.",
    "duplicate_ref": "Item reference {item} is listed more than once. Please confirm which entry is correct and withdraw the other.",
    "duplicate": "Items {item} appear to cover the same work. Please confirm whether both are required or one should be removed.",
    "unit": "Please confirm the unit of measurement for item {item} and restate the rate in a standard unit.",
    "rate_outlier": "The rate for item {item} differs significantly from comparable rates. Please provide a build-up of this rate.",
    "provisional_sum": "Provisional sums form a large share of the tender. Please break down items {item} into measured work where possible.",
    "vague_scope": "Please define the scope of item {item} more precisely; the current wording ('{phrase}') leaves it open.",
}


def template_clarification(finding: Finding) -> str:
    values = {"item": finding.item_ref or "n/a", **finding.evidence}
    key = finding.check
    if key == "duplicate" and "rows" in finding.evidence:
        key = "duplicate_ref"
    try:
        return TEMPLATES[key].format(**values)
    except (KeyError, ValueError):
        return f"Please clarify item {finding.item_ref}: {finding.message}"


def _parse_json_list(text: str) -> list[dict]:
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return [d for d in data if isinstance(d, dict)]


def add_clarifications(findings: list[Finding], use_llm: bool = True, model: str = DEFAULT_MODEL) -> str:
    """Fill in a clarification question for every finding.

    Returns "claude" or "template" so callers can show which path was used.
    """
    for finding in findings:
        finding.clarification = template_clarification(finding)

    if not use_llm or not findings or not os.environ.get("ANTHROPIC_API_KEY"):
        return "template"

    try:
        import anthropic

        client = anthropic.Anthropic()
        payload = [
            {"finding_id": f.finding_id, "check": f.check, "item": f.item_ref, "message": f.message, "evidence": f.evidence}
            for f in findings
        ]
        response = client.messages.create(
            model=model,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": json.dumps(payload, default=str)}],
        )
        text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    except Exception:  # noqa: BLE001  network, auth or model errors fall back to templates
        return "template"

    by_id = {f.finding_id: f for f in findings}
    used = False
    for item in _parse_json_list(text):
        finding = by_id.get(str(item.get("finding_id")))
        question = str(item.get("clarification", "")).strip()
        if finding and question:
            finding.clarification = question
            used = True
    return "claude" if used else "template"
