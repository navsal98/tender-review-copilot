"""Deterministic checks on a Schedule of Prices.

Each check takes the normalised DataFrame and returns a list of findings.
Rules run first and cheaply; the LLM only explains and prioritises what the
rules have already found, so every finding can be traced to a concrete rule.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import pandas as pd

from .models import Finding, Severity

ALLOWED_UNITS = {"m", "m2", "m3", "nr", "no", "kg", "t", "ls", "sum", "day", "week", "month", "hr", "item", "set", "lot"}

VAGUE_PATTERNS = [
    r"\bas required\b",
    r"\bas necessary\b",
    r"\bto be confirmed\b",
    r"\btbc\b",
    r"\btba\b",
    r"\betc\.?\b",
    r"\bmisc(ellaneous)?\b",
    r"\bgeneral items?\b",
    r"\ballow for\b",
]

PROVISIONAL_PATTERN = re.compile(r"\b(?:provisional|prov\. sum|p\.s\.|contingenc(?:y|ies))", re.IGNORECASE)


class _Counter:
    """Gives each finding a short, stable id like ARI-001."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.n = 0

    def next(self) -> str:
        self.n += 1
        return f"{self.prefix}-{self.n:03d}"


def check_arithmetic(df: pd.DataFrame, tolerance: float = 0.005) -> list[Finding]:
    """Flag lines where quantity x rate does not equal the stated amount."""
    ids = _Counter("ARI")
    findings: list[Finding] = []
    rows = df.dropna(subset=["quantity", "rate", "amount"])
    for _, row in rows.iterrows():
        expected = round(row["quantity"] * row["rate"], 2)
        diff = row["amount"] - expected
        if abs(diff) > max(1.0, tolerance * abs(expected)):
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="arithmetic",
                    severity=Severity.HIGH,
                    item_ref=row["item"],
                    message=(
                        f"Amount {row['amount']:,.2f} does not match quantity x rate "
                        f"({row['quantity']:,.2f} x {row['rate']:,.2f} = {expected:,.2f})."
                    ),
                    evidence={"expected": expected, "stated": float(row["amount"]), "difference": round(float(diff), 2)},
                )
            )
    return findings


def check_missing_values(df: pd.DataFrame) -> list[Finding]:
    """Flag priced lines with a missing or zero rate, quantity or amount."""
    ids = _Counter("MIS")
    findings: list[Finding] = []
    for _, row in df.iterrows():
        gaps = [col for col in ("quantity", "rate", "amount") if pd.isna(row[col])]
        zero_rate = not pd.isna(row["rate"]) and row["rate"] == 0
        if gaps or zero_rate:
            what = ", ".join(gaps) if gaps else "rate is zero"
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="missing_value",
                    severity=Severity.HIGH,
                    item_ref=row["item"],
                    message=f"Line is not fully priced ({what}). Unpriced items are often deemed included at no cost.",
                    evidence={"missing": gaps, "zero_rate": bool(zero_rate)},
                )
            )
    return findings


def check_duplicates(df: pd.DataFrame) -> list[Finding]:
    """Flag repeated item references and repeated descriptions."""
    ids = _Counter("DUP")
    findings: list[Finding] = []

    for ref, group in df[df["item"].duplicated(keep=False)].groupby("item"):
        findings.append(
            Finding(
                finding_id=ids.next(),
                check="duplicate",
                severity=Severity.MEDIUM,
                item_ref=ref,
                message=f"Item reference {ref} appears {len(group)} times.",
                evidence={"rows": group.index.tolist()},
            )
        )

    desc = df["description"].str.lower().str.replace(r"\s+", " ", regex=True)
    dup_desc = df[desc.duplicated(keep=False) & (desc != "")]
    for _, group in dup_desc.groupby(desc[dup_desc.index]):
        refs = group["item"].tolist()
        if len(set(refs)) > 1:
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="duplicate",
                    severity=Severity.MEDIUM,
                    item_ref=", ".join(refs),
                    message=f"Same description priced under {len(refs)} items ({', '.join(refs)}); possible double counting.",
                    evidence={"description": group["description"].iloc[0], "rates": group["rate"].tolist()},
                )
            )
    return findings


def check_units(df: pd.DataFrame, allowed: set[str] | None = None) -> list[Finding]:
    """Flag units outside the agreed list, which make rates hard to compare."""
    allowed = allowed or ALLOWED_UNITS
    ids = _Counter("UNI")
    findings: list[Finding] = []
    for _, row in df.iterrows():
        unit = row["unit"].lower().replace(".", "").replace(" ", "")
        if unit and unit not in allowed:
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="unit",
                    severity=Severity.LOW,
                    item_ref=row["item"],
                    message=f"Unit '{row['unit']}' is not in the standard unit list.",
                    evidence={"unit": row["unit"]},
                )
            )
    return findings


def check_rate_outliers(df: pd.DataFrame, benchmark: pd.DataFrame | None, high: float = 1.5, low: float = 0.6) -> list[Finding]:
    """Compare each rate with a benchmark rate for the same item.

    A rate far above the benchmark may be front-loading or an error; a rate far
    below it may signal a misunderstood scope or an unsustainable bid.
    """
    if benchmark is None or benchmark.empty:
        return []
    ids = _Counter("OUT")
    findings: list[Finding] = []
    merged = df.merge(benchmark[["item", "benchmark_rate"]], on="item", how="inner")
    merged = merged.dropna(subset=["rate", "benchmark_rate"])
    merged = merged[merged["benchmark_rate"] > 0]
    for _, row in merged.iterrows():
        ratio = row["rate"] / row["benchmark_rate"]
        if ratio >= high or ratio <= low:
            direction = "above" if ratio >= high else "below"
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="rate_outlier",
                    severity=Severity.HIGH if ratio >= 2 or ratio <= 0.4 else Severity.MEDIUM,
                    item_ref=row["item"],
                    message=(
                        f"Rate {row['rate']:,.2f} is {ratio:.1f}x the benchmark of "
                        f"{row['benchmark_rate']:,.2f} ({direction} the expected range)."
                    ),
                    evidence={
                        "rate": float(row["rate"]),
                        "benchmark": float(row["benchmark_rate"]),
                        "ratio": round(float(ratio), 2),
                    },
                )
            )
    return findings


def check_provisional_sums(df: pd.DataFrame, max_share: float = 0.10) -> list[Finding]:
    """Flag a tender where provisional sums take too large a share of the total."""
    total = df["amount"].sum(skipna=True)
    if total <= 0:
        return []
    mask = df["description"].str.contains(PROVISIONAL_PATTERN, na=False)
    provisional = df.loc[mask, "amount"].sum(skipna=True)
    share = provisional / total
    if share <= max_share:
        return []
    return [
        Finding(
            finding_id="PRO-001",
            check="provisional_sum",
            severity=Severity.MEDIUM,
            item_ref=", ".join(df.loc[mask, "item"]),
            message=(
                f"Provisional sums and contingencies are {share:.0%} of the tender total "
                f"(limit {max_share:.0%}); cost certainty is low."
            ),
            evidence={
                "provisional_total": round(float(provisional), 2),
                "tender_total": round(float(total), 2),
                "share": round(float(share), 3),
            },
        )
    ]


def check_vague_scope(df: pd.DataFrame, min_share: float = 0.02) -> list[Finding]:
    """Flag material lump-sum lines whose wording leaves the scope open."""
    ids = _Counter("VAG")
    findings: list[Finding] = []
    total = df["amount"].sum(skipna=True) or 1.0
    pattern = re.compile("|".join(VAGUE_PATTERNS), re.IGNORECASE)
    for _, row in df.iterrows():
        match = pattern.search(row["description"])
        amount = 0.0 if pd.isna(row["amount"]) else float(row["amount"])
        if match and amount / total >= min_share:
            findings.append(
                Finding(
                    finding_id=ids.next(),
                    check="vague_scope",
                    severity=Severity.MEDIUM,
                    item_ref=row["item"],
                    message=(f"Open-ended wording ('{match.group(0)}') on a line worth {amount / total:.1%} of the tender."),
                    evidence={"phrase": match.group(0), "amount": amount, "description": row["description"]},
                )
            )
    return findings


CHECKS: list[Callable[..., list[Finding]]] = [
    check_arithmetic,
    check_missing_values,
    check_duplicates,
    check_units,
    check_provisional_sums,
    check_vague_scope,
]


def run_all_checks(df: pd.DataFrame, benchmark: pd.DataFrame | None = None) -> list[Finding]:
    """Run every check and return findings sorted by severity."""
    findings: list[Finding] = []
    for check in CHECKS:
        findings.extend(check(df))
    findings.extend(check_rate_outliers(df, benchmark))
    return sorted(findings, key=lambda f: (f.severity.rank, f.check, f.finding_id))
