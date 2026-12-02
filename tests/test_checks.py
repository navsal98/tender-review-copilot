from pathlib import Path

import pandas as pd
import pytest

from tender_copilot.checks import (
    check_arithmetic,
    check_duplicates,
    check_missing_values,
    check_provisional_sums,
    check_rate_outliers,
    check_units,
    check_vague_scope,
    run_all_checks,
)
from tender_copilot.ingest import ScheduleError, load_benchmark, load_schedule, normalise_schedule
from tender_copilot.models import Severity

DATA = Path(__file__).resolve().parents[1] / "data"


def make(rows):
    return normalise_schedule(pd.DataFrame(rows, columns=["item", "description", "unit", "quantity", "rate", "amount"]))


@pytest.fixture
def clean():
    return make(
        [
            ["1.1", "Excavation in open trench", "m3", 100, 40, 4000],
            ["1.2", "Backfill with granular material", "m3", 80, 45, 3600],
            ["1.3", "Supply of line pipe", "m", 50, 500, 25000],
        ]
    )


def test_clean_schedule_has_no_findings(clean):
    assert run_all_checks(clean) == []


def test_arithmetic_error_is_flagged(clean):
    clean.loc[0, "amount"] = 4500
    findings = check_arithmetic(clean)
    assert len(findings) == 1
    assert findings[0].item_ref == "1.1"
    assert findings[0].evidence["difference"] == 500
    assert findings[0].severity is Severity.HIGH


def test_rounding_is_not_flagged(clean):
    clean.loc[0, "amount"] = 4000.4
    assert check_arithmetic(clean) == []


def test_missing_and_zero_rates(clean):
    clean.loc[1, "rate"] = None
    clean.loc[2, "rate"] = 0
    refs = {f.item_ref for f in check_missing_values(clean)}
    assert refs == {"1.2", "1.3"}


def test_duplicate_reference_and_description(clean):
    dup = make([["1.1", "Supply of line pipe", "m", 10, 500, 5000]])
    df = pd.concat([clean, dup], ignore_index=True)
    messages = [f.message for f in check_duplicates(df)]
    assert any("appears 2 times" in m for m in messages)
    assert any("double counting" in m for m in messages)


def test_nonstandard_unit(clean):
    clean.loc[2, "unit"] = "sq yd"
    assert [f.item_ref for f in check_units(clean)] == ["1.3"]


def test_rate_outlier_against_benchmark(clean):
    bench = pd.DataFrame({"item": ["1.1", "1.3"], "benchmark_rate": [40, 200]})
    findings = check_rate_outliers(clean, bench)
    assert [f.item_ref for f in findings] == ["1.3"]
    assert findings[0].evidence["ratio"] == 2.5


def test_no_benchmark_means_no_outlier_check(clean):
    assert check_rate_outliers(clean, None) == []


def test_provisional_sum_share(clean):
    ps = make([["9.1", "Provisional sum for utility diversions", "sum", 1, 10000, 10000]])
    df = pd.concat([clean, ps], ignore_index=True)
    findings = check_provisional_sums(df)
    assert len(findings) == 1 and findings[0].evidence["share"] > 0.1


def test_vague_scope_only_when_material(clean):
    small = make([["9.2", "Miscellaneous items as required", "ls", 1, 100, 100]])
    assert check_vague_scope(pd.concat([clean, small], ignore_index=True)) == []
    big = make([["9.2", "Miscellaneous items as required", "ls", 1, 5000, 5000]])
    assert len(check_vague_scope(pd.concat([clean, big], ignore_index=True))) == 1


def test_sample_tender_finds_all_planted_issues():
    df = load_schedule(DATA / "sample_schedule.csv")
    findings = run_all_checks(df, load_benchmark(DATA / "benchmark_rates.csv"))
    checks = {f.check for f in findings}
    assert checks == {"arithmetic", "missing_value", "rate_outlier", "duplicate", "provisional_sum", "vague_scope", "unit"}
    # high-severity findings come first
    assert [f.severity for f in findings][:3] == [Severity.HIGH] * 3


def test_header_aliases_and_thousand_separators(tmp_path):
    path = tmp_path / "sop.csv"
    path.write_text('Item No,Particulars,Unit,Qty,Unit Rate,Total\n1,Pipe,m,"1,000","2.50","2,500.00"\n')
    df = load_schedule(path)
    assert df.loc[0, "quantity"] == 1000 and df.loc[0, "amount"] == 2500


def test_missing_columns_raise(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Item,Description\n1,Pipe\n")
    with pytest.raises(ScheduleError):
        load_schedule(path)
