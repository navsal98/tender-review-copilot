"""Compare several bids for the same tender ("bid levelling").

A procurement team rarely looks at one bid alone. This module lines bids up
item by item and flags the patterns evaluators look for:

* scope gaps: an item one bidder priced and another left out
* rate outliers against the other bidders (no external benchmark needed)
* front-loading: a bidder putting an unusual share of its price into the
  early sections (mobilisation, preliminaries), which improves its cash
  flow and leaves the client exposed if the contract ends early
* the price spread between the lowest and highest bid
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .ingest import load_schedule


@dataclass
class BidComparison:
    bidders: list[str]
    totals: pd.Series
    levelled_totals: pd.Series
    rates: pd.DataFrame
    amounts: pd.DataFrame
    flags: list[dict] = field(default_factory=list)

    @property
    def ranking(self) -> list[tuple[str, float, float]]:
        """(bidder, submitted total, levelled total), cheapest levelled total first."""
        order = self.levelled_totals.sort_values().index
        return [(b, float(self.totals[b]), float(self.levelled_totals[b])) for b in order]

    @property
    def spread(self) -> float:
        low, high = self.levelled_totals.min(), self.levelled_totals.max()
        return float((high - low) / low) if low else 0.0


def _section(item: str) -> str:
    return str(item).split(".")[0]


def compare_bids(
    bids: dict[str, pd.DataFrame],
    outlier_ratio: float = 1.4,
    early_sections: tuple[str, ...] = ("1",),
    frontload_margin: float = 0.05,
) -> BidComparison:
    if len(bids) < 2:
        raise ValueError("Need at least two bids to compare")
    bidders = list(bids)

    # One row per item, one column per bidder. Duplicate refs are summed for amounts.
    amounts = pd.DataFrame({b: df.groupby("item")["amount"].sum(min_count=1) for b, df in bids.items()})
    rates = pd.DataFrame({b: df.groupby("item")["rate"].first() for b, df in bids.items()})
    descriptions = pd.concat([df.set_index("item")["description"] for df in bids.values()])
    descriptions = descriptions[~descriptions.index.duplicated()]
    totals = amounts.sum(skipna=True)
    # Levelling: price each gap at the median of the bidders who did price it, so totals compare like for like.
    filled = amounts.apply(lambda row: row.fillna(row.median()), axis=1)
    levelled = filled.sum(skipna=True)
    flags: list[dict] = []

    # Scope gaps
    for item, row in amounts.iterrows():
        missing = [b for b in bidders if pd.isna(row[b])]
        if missing and len(missing) < len(bidders):
            flags.append(
                {
                    "type": "scope_gap",
                    "item": item,
                    "bidders": missing,
                    "detail": f"Item {item} ({descriptions.get(item, '')}) not priced by {', '.join(missing)}",
                }
            )

    # Rate outliers against the median of the other bids
    for item, row in rates.iterrows():
        priced = row.dropna()
        if len(priced) < 2:
            continue
        ref = float(priced.median())  # median of all bids is robust to a single outlier
        if ref <= 0:
            continue
        for bidder, rate in priced.items():
            ratio = float(rate) / ref
            if ratio >= outlier_ratio or ratio <= 1 / outlier_ratio:
                flags.append(
                    {
                        "type": "rate_outlier",
                        "item": item,
                        "bidders": [bidder],
                        "ratio": round(ratio, 2),
                        "detail": f"{bidder} rate for {item} is {ratio:.2f}x the median of all bids ({rate:,.2f} vs {ref:,.2f})",
                    }
                )

    # Front-loading: share of total in the early sections compared with peers
    early_mask = amounts.index.map(lambda i: _section(i) in early_sections)
    early_share = amounts[early_mask].sum(skipna=True) / totals
    for bidder in bidders:
        peers = early_share.drop(bidder)
        ref = float(peers.median())
        share = float(early_share[bidder])
        if share - ref >= frontload_margin:
            flags.append(
                {
                    "type": "front_loading",
                    "item": f"section {', '.join(early_sections)}",
                    "bidders": [bidder],
                    "share": round(share, 3),
                    "detail": f"{bidder} puts {share:.1%} of its price in early sections vs {ref:.1%} for the other bidders",
                }
            )

    return BidComparison(bidders=bidders, totals=totals, levelled_totals=levelled, rates=rates, amounts=amounts, flags=flags)


def load_bids(paths: list[str | Path], names: list[str] | None = None) -> dict[str, pd.DataFrame]:
    names = names or [Path(p).stem.replace("_", " ").title() for p in paths]
    if len(names) != len(paths):
        raise ValueError("Give one name per bid file")
    return {n: load_schedule(p) for n, p in zip(names, paths, strict=True)}


def render_comparison(cmp: BidComparison, title: str = "Bid Comparison") -> str:
    lowest = cmp.ranking[0][2]
    lines = [
        f"# {title}",
        "",
        "## Ranking",
        "",
        "Levelled total prices every scope gap at the median of the bidders who priced it, so bids compare like for like.",
        "",
        "| Rank | Bidder | Submitted total | Levelled total | vs lowest levelled |",
        "|---|---|---|---|---|",
    ]
    for i, (bidder, total, levelled) in enumerate(cmp.ranking, start=1):
        lines.append(f"| {i} | {bidder} | {total:,.2f} | {levelled:,.2f} | {(levelled - lowest) / lowest:+.1%} |")
    lines += ["", f"Spread between lowest and highest levelled bid: {cmp.spread:.1%}", "", "## Flags", ""]
    order = {"front_loading": 0, "scope_gap": 1, "rate_outlier": 2}
    if not cmp.flags:
        lines.append("No flags.")
    for f in sorted(cmp.flags, key=lambda f: (order[f["type"]], str(f["item"]))):
        lines.append(f"- **{f['type'].replace('_', ' ')}**: {f['detail']}")
    lines += [
        "",
        "## Notes for the evaluation panel",
        "",
        "- The lowest total is not automatically the best value. Check scope gaps before comparing totals: "
        + "a missing item may be excluded or priced elsewhere.",
        "- Front-loaded bids should be normalised, or payment tied to milestones, before award.",
    ]
    return "\n".join(lines) + "\n"
