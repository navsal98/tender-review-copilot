from pathlib import Path

import pandas as pd
import pytest

from tender_copilot.cli import main
from tender_copilot.compare import compare_bids, load_bids, render_comparison
from tender_copilot.ingest import normalise_schedule

BIDS = sorted((Path(__file__).resolve().parents[1] / "data" / "bids").glob("*.csv"))


def bid(rows):
    return normalise_schedule(pd.DataFrame(rows, columns=["item", "description", "unit", "quantity", "rate", "amount"]))


BASE = [
    ["1.1", "Mobilisation", "ls", 1, 1000, 1000],
    ["2.1", "Excavation", "m3", 100, 40, 4000],
    ["2.2", "Pipe laying", "m", 100, 50, 5000],
]


def test_needs_two_bids():
    with pytest.raises(ValueError):
        compare_bids({"A": bid(BASE)})


def test_identical_bids_have_no_flags():
    result = compare_bids({"A": bid(BASE), "B": bid(BASE), "C": bid(BASE)})
    assert result.flags == [] and result.spread == 0


def test_scope_gap_and_levelling():
    gap = bid([r for r in BASE if r[0] != "2.2"])
    result = compare_bids({"A": bid(BASE), "B": bid(BASE), "C": gap})
    assert any(f["type"] == "scope_gap" and f["bidders"] == ["C"] for f in result.flags)
    assert result.totals["C"] == 5000
    assert result.levelled_totals["C"] == 10000  # gap priced at the others' median


def test_outlier_uses_median_of_all_bids():
    high = [r[:] for r in BASE]
    high[1][4], high[1][5] = 80, 8000
    result = compare_bids({"A": bid(BASE), "B": bid(BASE), "C": bid(high)})
    outliers = [f for f in result.flags if f["type"] == "rate_outlier"]
    assert [(f["bidders"], f["item"]) for f in outliers] == [(["C"], "2.1")]


def test_front_loading():
    front = [r[:] for r in BASE]
    front[0][4], front[0][5] = 4000, 4000
    front[2][4], front[2][5] = 20, 2000
    result = compare_bids({"A": bid(BASE), "B": bid(BASE), "C": bid(front)})
    assert any(f["type"] == "front_loading" and f["bidders"] == ["C"] for f in result.flags)


def test_sample_bids_tell_the_story():
    result = compare_bids(load_bids(BIDS))
    types = {(f["type"], f["bidders"][0]) for f in result.flags}
    assert ("front_loading", "Bidder C") in types
    assert ("scope_gap", "Bidder B") in types
    assert result.ranking[0][0] == "Bidder B"
    # levelling narrows the apparent gap between bids
    raw_spread = (result.totals.max() - result.totals.min()) / result.totals.min()
    assert result.spread < raw_spread
    assert "Levelled total" in render_comparison(result)


def test_cli_compare(tmp_path):
    out = tmp_path / "cmp.md"
    assert main(["compare", *map(str, BIDS), "--out", str(out)]) == 0
    assert out.read_text().startswith("# Bid Comparison")
    assert main(["compare", str(BIDS[0])]) == 2
