"""
scripts/dwh/build_dim_supplier.py

Build dim_supplier from staging:
- suppliers.csv

Output:
- data/dwh/dim_supplier.csv

Run:
python -m scripts.dwh.build_dim_supplier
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


REQUIRED_SUPPLIERS_COLS = [
    "supplier_id",
    "supplier_name",
    "supplier_contact_person",
    "supplier_email",
    "supplier_phone",
    "supplier_address",
    "supplier_city",
    "supplier_state",
    "supplier_country",
    "supplier_zipcode",
    "supplier_rating",
    "payment_terms",
]


def _to_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    suppliers_path = PATHS.STAGING_DIR / "suppliers.csv"
    suppliers = read_csv(suppliers_path)

    checks: list[CheckResult] = []

    # Required columns
    checks.append(check_required_columns(suppliers, REQUIRED_SUPPLIERS_COLS, "suppliers_required_columns"))

    # PK uniqueness
    checks.append(check_primary_key_unique(suppliers, ["supplier_id"], "suppliers_pk_unique", allow_nulls=False))

    # Clean string cols (strip)
    str_cols = [
        "supplier_id",
        "supplier_name",
        "supplier_contact_person",
        "supplier_email",
        "supplier_phone",
        "supplier_address",
        "supplier_city",
        "supplier_state",
        "supplier_country",
        "supplier_zipcode",
        "payment_terms",
    ]
    for col in str_cols:
        if col in suppliers.columns:
            suppliers[col] = suppliers[col].astype(str).str.strip()

    # Numeric: rating (coerce)
    if "supplier_rating" in suppliers.columns:
        suppliers["supplier_rating"] = _to_float(suppliers["supplier_rating"])

        # rating should not be negative; (optionally later we can clamp to 0..5)
        checks.append(check_non_negative(suppliers, ["supplier_rating"], "supplier_rating_non_negative"))

    # Build dim_supplier
    dim_supplier = suppliers[[
        "supplier_id",
        "supplier_name",
        "supplier_contact_person",
        "supplier_email",
        "supplier_phone",
        "supplier_address",
        "supplier_city",
        "supplier_state",
        "supplier_country",
        "supplier_zipcode",
        "supplier_rating",
        "payment_terms",
    ]].copy()

    dim_supplier = dim_supplier.dropna(subset=["supplier_id"]).copy()
    dim_supplier = dim_supplier.drop_duplicates(subset=["supplier_id"], keep="first").reset_index(drop=True)

    # Surrogate key
    dim_supplier.insert(0, "supplier_key", range(1, len(dim_supplier) + 1))

    # Final checks
    checks.append(
        CheckResult(
            name="dim_supplier_rowcount_gt_0",
            passed=(len(dim_supplier) > 0),
            details={"rows": int(len(dim_supplier))},
        )
    )
    checks.append(
        CheckResult(
            name="dim_supplier_supplier_id_unique",
            passed=dim_supplier["supplier_id"].is_unique,
            details={"unique": bool(dim_supplier["supplier_id"].is_unique)},
        )
    )

    out_path = PATHS.DWH_DIR / "dim_supplier.csv"
    write_csv(dim_supplier, out_path)

    report_path = write_quality_report(
        report_name="dim_supplier_report",
        checks=checks,
        profile={
            "suppliers_profile": basic_table_profile(suppliers),
            "dim_supplier_rows": int(len(dim_supplier)),
        },
    )

    print("✅ dim_supplier built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(dim_supplier)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
