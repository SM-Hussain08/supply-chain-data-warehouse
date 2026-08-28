"""
scripts/dwh/build_purchase_mart.py

Build a denormalized purchase mart for BI + Streamlit time slicers.

Grain:
- one row per purchase_order_item_id

Inputs:
- data/dwh/fact_purchase_order_line.csv
- data/dwh/dim_date.csv
- data/dwh/dim_product.csv
- data/dwh/dim_supplier.csv

Output:
- data/dwh_mart/purchase_mart.csv

Run:
python -m scripts.dwh.build_purchase_mart
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv
from scripts.common.utils_quality import (
    CheckResult,
    check_required_columns,
    check_primary_key_unique,
    write_quality_report,
)


REQ_FACT_COLS = [
    "purchase_order_item_id",
    "purchase_order_id",
    "purchase_order_status",
    "po_date_key",
    "expected_delivery_date_key",
    "actual_delivery_date_key",
    "product_key",
    "supplier_key",
    "quantity_ordered",
    "quantity_received",
    "unit_cost",
    "total_cost",
    "lead_time_days",
]


def main() -> None:
    ensure_dir(PATHS.DWH_MART_DIR)

    fact = read_csv(PATHS.DWH_DIR / "fact_purchase_order_line.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")
    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_supplier = read_csv(PATHS.DWH_DIR / "dim_supplier.csv")

    checks: list[CheckResult] = []
    checks.append(check_required_columns(fact, REQ_FACT_COLS, "purchase_fact_required_cols"))

    # Ensure grain uniqueness
    checks.append(check_primary_key_unique(fact, ["purchase_order_item_id"], "purchase_fact_pk_unique", allow_nulls=False))

    # Join date keys to actual dates (for time slicers)
    # Note: dim_date.full_date is fine for Streamlit filtering.
    dim_date_small = dim_date[["date_key", "full_date"]].copy()

    m = fact.merge(
        dim_date_small.rename(columns={"date_key": "po_date_key", "full_date": "po_date"}),
        how="left",
        on="po_date_key",
    ).merge(
        dim_date_small.rename(columns={"date_key": "expected_delivery_date_key", "full_date": "expected_delivery_date"}),
        how="left",
        on="expected_delivery_date_key",
    ).merge(
        dim_date_small.rename(columns={"date_key": "actual_delivery_date_key", "full_date": "actual_delivery_date"}),
        how="left",
        on="actual_delivery_date_key",
    )

    # Join product + supplier descriptive fields
    m = m.merge(
        dim_product[["product_key", "product_id", "product_name", "category_name", "label", "list_price"]],
        how="left",
        on="product_key",
    ).merge(
        dim_supplier[["supplier_key", "supplier_id", "supplier_name", "supplier_city", "supplier_country", "supplier_rating", "payment_terms"]],
        how="left",
        on="supplier_key",
    )

    # Compute delay metrics (works overall and under time slicers)
    # Delay: actual - expected (only where both dates exist)
    m["expected_delivery_date"] = pd.to_datetime(m["expected_delivery_date"], errors="coerce")
    m["actual_delivery_date"] = pd.to_datetime(m["actual_delivery_date"], errors="coerce")
    m["po_date"] = pd.to_datetime(m["po_date"], errors="coerce")

    m["time_delay_days"] = (m["actual_delivery_date"] - m["expected_delivery_date"]).dt.days.astype("Int64")
    m["is_late"] = (m["time_delay_days"] > 0).astype("Int64")

    # Lead time (if missing in fact for any row, we can compute from dates)
    # lead_time_days already exists; keep it but ensure numeric
    m["lead_time_days"] = pd.to_numeric(m["lead_time_days"], errors="coerce").astype("Int64")

    # Fill rate (row-level; dashboard can aggregate)
    m["fill_rate"] = pd.to_numeric(m["quantity_received"], errors="coerce") / pd.to_numeric(m["quantity_ordered"], errors="coerce")
    m.loc[~np.isfinite(m["fill_rate"]), "fill_rate"] = pd.NA


    # Select final columns (denormalized + clean)
    purchase_mart = m[[
        "purchase_order_id",
        "purchase_order_item_id",
        "purchase_order_status",
        "po_date_key",
        "po_date",
        "expected_delivery_date_key",
        "expected_delivery_date",
        "actual_delivery_date_key",
        "actual_delivery_date",
        "product_key",
        "product_id",
        "product_name",
        "category_name",
        "label",
        "list_price",
        "supplier_key",
        "supplier_id",
        "supplier_name",
        "supplier_city",
        "supplier_country",
        "supplier_rating",
        "payment_terms",
        "quantity_ordered",
        "quantity_received",
        "unit_cost",
        "total_cost",
        "lead_time_days",
        "time_delay_days",
        "is_late",
        "fill_rate",
    ]].copy()

    # Minimal sanity checks
    checks.append(CheckResult(
        name="purchase_mart_rowcount_gt_0",
        passed=(len(purchase_mart) > 0),
        details={"rows": int(len(purchase_mart))}
    ))

    out_path = PATHS.DWH_MART_DIR / "purchase_mart.csv"
    write_csv(purchase_mart, out_path)

    report_path = write_quality_report(
        report_name="purchase_mart_report",
        checks=checks,
        profile={
            "rows": int(len(purchase_mart)),
            "null_po_date": int(purchase_mart["po_date"].isna().sum()),
            "null_supplier_name": int(purchase_mart["supplier_name"].isna().sum()),
            "avg_supplier_rating": float(pd.to_numeric(purchase_mart["supplier_rating"], errors="coerce").mean()),
            "avg_time_delay_days": float(pd.to_numeric(purchase_mart["time_delay_days"], errors="coerce").mean()),
            "late_rate": float(pd.to_numeric(purchase_mart["is_late"], errors="coerce").mean()),
        },
    )

    print("✅ purchase_mart built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(purchase_mart)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
