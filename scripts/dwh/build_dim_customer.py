"""
scripts/dwh/build_dim_customer.py

Build dim_customer from staging:
- customers.csv

Output:
- data/dwh/dim_customer.csv

Run:
python -m scripts.dwh.build_dim_customer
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
    write_quality_report,
)


REQUIRED_CUSTOMERS_COLS = [
    "customer_id",
    "customer_segment",
    "customer_city",
    "customer_state",
    "customer_country",
    "customer_zipcode",
    "latitude",
    "longitude",
    "market",
]


def _to_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    customers_path = PATHS.STAGING_DIR / "customers.csv"
    customers = read_csv(customers_path)

    checks: list[CheckResult] = []

    # Required columns
    checks.append(check_required_columns(customers, REQUIRED_CUSTOMERS_COLS, "customers_required_columns"))

    # PK uniqueness
    checks.append(check_primary_key_unique(customers, ["customer_id"], "customers_pk_unique", allow_nulls=False))

    # Clean / standardize strings
    for col in [
        "customer_id",
        "customer_segment",
        "customer_city",
        "customer_state",
        "customer_country",
        "market",
    ]:
        if col in customers.columns:
            customers[col] = customers[col].astype(str).str.strip()

    # Keep zipcode as string (avoid losing leading zeros; your sample had 0)
    if "customer_zipcode" in customers.columns:
        customers["customer_zipcode"] = customers["customer_zipcode"].astype(str).str.strip()

    # Numeric columns
    if "latitude" in customers.columns:
        customers["latitude"] = _to_float(customers["latitude"])
    if "longitude" in customers.columns:
        customers["longitude"] = _to_float(customers["longitude"])

    # Build dim_customer
    dim_customer = customers[[
        "customer_id",
        "customer_segment",
        "customer_city",
        "customer_state",
        "customer_country",
        "customer_zipcode",
        "latitude",
        "longitude",
        "market",
    ]].copy()

    # Drop null customer_id just in case
    dim_customer = dim_customer.dropna(subset=["customer_id"]).copy()

    # Deduplicate (keep first)
    dim_customer = dim_customer.drop_duplicates(subset=["customer_id"], keep="first").reset_index(drop=True)

    # Surrogate key
    dim_customer.insert(0, "customer_key", range(1, len(dim_customer) + 1))

    # Final checks
    checks.append(
        CheckResult(
            name="dim_customer_rowcount_gt_0",
            passed=(len(dim_customer) > 0),
            details={"rows": int(len(dim_customer))},
        )
    )
    checks.append(
        CheckResult(
            name="dim_customer_customer_id_unique",
            passed=dim_customer["customer_id"].is_unique,
            details={"unique": bool(dim_customer["customer_id"].is_unique)},
        )
    )

    out_path = PATHS.DWH_DIR / "dim_customer.csv"
    write_csv(dim_customer, out_path)

    report_path = write_quality_report(
        report_name="dim_customer_report",
        checks=checks,
        profile={
            "customers_profile": basic_table_profile(customers),
            "dim_customer_rows": int(len(dim_customer)),
        },
    )

    print("✅ dim_customer built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(dim_customer)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
