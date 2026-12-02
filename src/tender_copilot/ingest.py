"""Load a Schedule of Prices from CSV or Excel into a clean DataFrame."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["item", "description", "unit", "quantity", "rate", "amount"]

# Common header spellings seen in tender documents, mapped to our names.
COLUMN_ALIASES = {
    "item no": "item",
    "item no.": "item",
    "ref": "item",
    "item ref": "item",
    "desc": "description",
    "particulars": "description",
    "qty": "quantity",
    "unit rate": "rate",
    "rate (sgd)": "rate",
    "rate (eur)": "rate",
    "total": "amount",
    "amount (sgd)": "amount",
    "amount (eur)": "amount",
}

NUMERIC_COLUMNS = ["quantity", "rate", "amount"]


class ScheduleError(ValueError):
    """Raised when a file cannot be read as a Schedule of Prices."""


def _normalise_header(name: str) -> str:
    key = str(name).strip().lower()
    return COLUMN_ALIASES.get(key, key)


def load_schedule(path: str | Path) -> pd.DataFrame:
    """Read a Schedule of Prices and return it with standard column names.

    Numbers written with thousands separators ("12,500.00") are parsed, and
    blank cells become NaN so the checks can flag them instead of crashing.
    """
    path = Path(path)
    if not path.exists():
        raise ScheduleError(f"File not found: {path}")

    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
    else:
        raise ScheduleError(f"Unsupported file type: {path.suffix}")

    return normalise_schedule(df)


def normalise_schedule(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns, check required ones exist and coerce numeric fields."""
    df = df.rename(columns=_normalise_header).copy()

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ScheduleError(f"Missing required columns: {', '.join(missing)}")

    df["item"] = df["item"].astype(str).str.strip()
    df["description"] = df["description"].fillna("").astype(str).str.strip()
    df["unit"] = df["unit"].fillna("").astype(str).str.strip()

    for col in NUMERIC_COLUMNS:
        cleaned = df[col].astype(str).str.replace(",", "", regex=False).str.strip()
        cleaned = cleaned.replace({"": None, "nan": None, "None": None, "-": None})
        df[col] = pd.to_numeric(cleaned, errors="coerce").astype(float)

    return df[REQUIRED_COLUMNS + [c for c in df.columns if c not in REQUIRED_COLUMNS]]


def load_benchmark(path: str | Path) -> pd.DataFrame:
    """Read reference rates with columns: item, benchmark_rate (unit optional)."""
    df = pd.read_csv(path)
    df = df.rename(columns=_normalise_header)
    if not {"item", "benchmark_rate"}.issubset(df.columns):
        raise ScheduleError("Benchmark file needs 'item' and 'benchmark_rate' columns")
    df["item"] = df["item"].astype(str).str.strip()
    df["benchmark_rate"] = pd.to_numeric(df["benchmark_rate"], errors="coerce")
    return df
