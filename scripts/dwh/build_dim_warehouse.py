"""
scripts/dwh/build_dim_warehouse.py

Build dim_warehouse from staging:
- warehouses.csv

Output:
- data/dwh/dim_warehouse.csv

Run:
python -m scripts.dwh.build_dim_warehouse
"""

from __future__ import annotations

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv
from scripts.common.utils_quality import (
    CheckResult,
    basic_table_profile,
    check_primary_key_unique,
    check_required_columns,
    check_non_negative,
    write_quality_report,
)


REQUIRED_WAREHOUSES_COLS = [
    "warehouse_id",
    "warehouse_name",
    "warehouse_address",
    "warehouse_city",
    "warehouse_state",
    "warehouse_country",
    "warehouse_zipcode",
    "warehouse_capacity",
    "warehouse_manager",
]


def _to_int(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    # keep as pandas Int64 to allow NA
    return s.round().astype("Int64")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    warehouses_path = PATHS.STAGING_DIR / "warehouses.csv"
    warehouses = read_csv(warehouses_path)

    checks: list[CheckResult] = []

    # Required columns
    checks.append(check_required_columns(warehouses, REQUIRED_WAREHOUSES_COLS, "warehouses_required_columns"))

    # PK uniqueness
    checks.append(check_primary_key_unique(warehouses, ["warehouse_id"], "warehouses_pk_unique", allow_nulls=False))

    # Clean string cols (strip)
    str_cols = [
        "warehouse_id",
        "warehouse_name",
        "warehouse_address",
        "warehouse_city",
        "warehouse_state",
        "warehouse_country",
        "warehouse_zipcode",
        "warehouse_manager",
    ]
    for col in str_cols:
        if col in warehouses.columns:
            warehouses[col] = warehouses[col].astype(str).str.strip()

    # Numeric: capacity
    if "warehouse_capacity" in warehouses.columns:
        warehouses["warehouse_capacity"] = _to_int(warehouses["warehouse_capacity"])
        checks.append(check_non_negative(warehouses, ["warehouse_capacity"], "warehouse_capacity_non_negative"))

    # Build dim_warehouse
    dim_warehouse = warehouses[[
        "warehouse_id",
        "warehouse_name",
        "warehouse_address",
        "warehouse_city",
        "warehouse_state",
        "warehouse_country",
        "warehouse_zipcode",
        "warehouse_capacity",
        "warehouse_manager",
    ]].copy()

    dim_warehouse = dim_warehouse.dropna(subset=["warehouse_id"]).copy()
    dim_warehouse = dim_warehouse.drop_duplicates(subset=["warehouse_id"], keep="first").reset_index(drop=True)

    # Surrogate key
    dim_warehouse.insert(0, "warehouse_key", range(1, len(dim_warehouse) + 1))

    # Final checks
    checks.append(
        CheckResult(
            name="dim_warehouse_rowcount_gt_0",
            passed=(len(dim_warehouse) > 0),
            details={"rows": int(len(dim_warehouse))},
        )
    )
    checks.append(
        CheckResult(
            name="dim_warehouse_warehouse_id_unique",
            passed=dim_warehouse["warehouse_id"].is_unique,
            details={"unique": bool(dim_warehouse["warehouse_id"].is_unique)},
        )
    )

    out_path = PATHS.DWH_DIR / "dim_warehouse.csv"
    write_csv(dim_warehouse, out_path)

    report_path = write_quality_report(
        report_name="dim_warehouse_report",
        checks=checks,
        profile={
            "warehouses_profile": basic_table_profile(warehouses),
            "dim_warehouse_rows": int(len(dim_warehouse)),
        },
    )

    print("✅ dim_warehouse built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(dim_warehouse)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
