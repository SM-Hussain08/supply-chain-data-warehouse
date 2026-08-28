"""
scripts/dwh/build_dim_date.py

Builds dim_date from all date fields found in staging tables.

Input:
- data/staging/orders.csv
- data/staging/purchase_orders.csv
- data/staging/inventory.csv
- data/staging/product_supplier.csv (optional)

Output:
- data/dwh/dim_date.csv

Run:
python -m scripts.dwh.build_dim_date
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Set

import pandas as pd

from scripts.common.config import PATHS, DATE_COLUMNS_BY_TABLE
from scripts.common.utils_io import ensure_dir, read_csv, write_csv
from scripts.common.utils_quality import (
    CheckResult,
    check_required_columns,
    write_quality_report,
)


def _parse_dates(series: pd.Series) -> pd.Series:
    """
    Parse a column into pandas datetime (date-level).
    Handles messy values gracefully; invalid -> NaT.
    """
    # Convert to string first to handle mixed types; then parse
    dt = pd.to_datetime(series, errors="coerce", utc=False)
    # We only care about date (not time)
    return dt.dt.date


def collect_unique_dates() -> tuple[Set[pd.Timestamp], List[CheckResult], dict]:
    """
    Reads staging tables and collects unique dates based on DATE_COLUMNS_BY_TABLE.
    Returns:
    - unique_dates: set of python date objects
    - checks: list of CheckResult
    - meta: dict of helpful counts
    """
    unique_dates: Set = set()
    checks: List[CheckResult] = []
    meta: dict = {"tables_scanned": {}, "total_dates_added": 0}

    for table_name, date_cols in DATE_COLUMNS_BY_TABLE.items():
        csv_path = PATHS.STAGING_DIR / f"{table_name}.csv"

        # Some tables are optional; if missing, just report and skip
        if not csv_path.exists():
            checks.append(
                CheckResult(
                    name=f"{table_name}_csv_exists",
                    passed=False,
                    details={"csv_path": str(csv_path), "note": "missing staging CSV, skipped"},
                )
            )
            continue

        df = read_csv(csv_path)

        # Required columns check
        checks.append(check_required_columns(df, date_cols, check_name=f"{table_name}_date_columns_present"))

        # Collect dates
        table_added = 0
        for c in date_cols:
            if c not in df.columns:
                continue
            parsed = _parse_dates(df[c])
            vals = set([d for d in parsed.dropna().unique().tolist() if d is not None])
            unique_dates.update(vals)
            table_added += len(vals)

        meta["tables_scanned"][table_name] = {
            "csv_path": str(csv_path),
            "date_cols": date_cols,
            "unique_dates_found_in_table": table_added,
        }
        meta["total_dates_added"] += table_added

    return unique_dates, checks, meta


def build_dim_date(unique_dates: Set) -> pd.DataFrame:
    """
    Build a dim_date DataFrame from unique date values.
    date_key = yyyymmdd integer.
    """
    if not unique_dates:
        raise ValueError("No dates found to build dim_date. Check staging CSVs and date columns.")

    # The inventory snapshot is generated for the run date, so the calendar
    # dimension must always contain today even when the source data ends earlier.
    unique_dates = {pd.Timestamp(d).normalize() for d in unique_dates}
    unique_dates.add(pd.Timestamp.today().normalize())

    df = pd.DataFrame({"full_date": sorted(list(unique_dates))})
    df["full_date"] = pd.to_datetime(df["full_date"])

    df["date_key"] = df["full_date"].dt.strftime("%Y%m%d").astype(int)
    df["year"] = df["full_date"].dt.year.astype(int)
    df["quarter"] = df["full_date"].dt.quarter.astype(int)
    df["month"] = df["full_date"].dt.month.astype(int)
    df["day"] = df["full_date"].dt.day.astype(int)

    # ISO week number (more consistent)
    iso = df["full_date"].dt.isocalendar()
    df["week"] = iso.week.astype(int)

    # Keep nice ordering
    df = df[["date_key", "full_date", "year", "quarter", "month", "day", "week"]].sort_values("date_key")

    # Enforce uniqueness
    if df["date_key"].duplicated().any():
        raise ValueError("Duplicate date_key detected while building dim_date.")

    return df


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    unique_dates, checks, meta = collect_unique_dates()
    dim_date = build_dim_date(unique_dates)

    out_path = PATHS.DWH_DIR / "dim_date.csv"
    write_csv(dim_date, out_path)

    # Add summary checks
    checks.append(
        CheckResult(
            name="dim_date_rowcount_gt_0",
            passed=(len(dim_date) > 0),
            details={"rows": int(len(dim_date))},
        )
    )

    checks.append(
        CheckResult(
            name="dim_date_date_key_unique",
            passed=(dim_date["date_key"].is_unique),
            details={"unique": bool(dim_date["date_key"].is_unique)},
        )
    )

    report_path = write_quality_report(
        report_name="dim_date_report",
        checks=checks,
        profile={
            "dim_date_rows": int(len(dim_date)),
            "min_date": str(dim_date["full_date"].min().date()),
            "max_date": str(dim_date["full_date"].max().date()),
            "meta": meta,
        },
    )

    print("✅ dim_date built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(dim_date)}")
    print(f"Min date: {dim_date['full_date'].min().date()}  Max date: {dim_date['full_date'].max().date()}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
