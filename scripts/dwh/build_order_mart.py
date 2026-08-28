"""
scripts/dwh/build_order_mart.py

Build a denormalized sales/order mart for BI + Streamlit time slicers.

Grain:
- one row per order_item_id

Inputs:
- data/dwh/fact_sales_order_line.csv
- data/dwh/dim_date.csv
- data/dwh/dim_product.csv
- data/dwh/dim_customer.csv

Output:
- data/dwh_mart/order_mart.csv

Run:
python -m scripts.dwh.build_order_mart
"""

from __future__ import annotations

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
    "order_item_id",
    "order_id",
    "order_status",
    "shipping_mode",
    "order_date_key",
    "ship_date_key",
    "product_key",
    "customer_key",
    "order_qty",
    "unit_price",
    "discount_amount",
    "discount_rate",
    "sales_amount",
    "profit_ratio",
]


def main() -> None:
    ensure_dir(PATHS.DWH_MART_DIR)

    fact = read_csv(PATHS.DWH_DIR / "fact_sales_order_line.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")
    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_customer = read_csv(PATHS.DWH_DIR / "dim_customer.csv")

    checks: list[CheckResult] = []
    checks.append(check_required_columns(fact, REQ_FACT_COLS, "sales_fact_required_cols"))
    checks.append(check_primary_key_unique(fact, ["order_item_id"], "sales_fact_pk_unique", allow_nulls=False))

    dim_date_small = dim_date[["date_key", "full_date"]].copy()

    m = fact.merge(
        dim_date_small.rename(columns={"date_key": "order_date_key", "full_date": "order_date"}),
        how="left",
        on="order_date_key",
    ).merge(
        dim_date_small.rename(columns={"date_key": "ship_date_key", "full_date": "ship_date"}),
        how="left",
        on="ship_date_key",
    )

    # Join product/customer attributes
    m = m.merge(
        dim_product[["product_key", "product_id", "product_name", "category_name", "label", "list_price"]],
        how="left",
        on="product_key",
    ).merge(
        dim_customer[["customer_key", "customer_id", "customer_segment", "customer_city", "customer_state", "customer_country", "market"]],
        how="left",
        on="customer_key",
    )

    # Type conversions for stable aggregations
    m["order_date"] = pd.to_datetime(m["order_date"], errors="coerce")
    m["ship_date"] = pd.to_datetime(m["ship_date"], errors="coerce")

    for c in ["order_qty", "unit_price", "discount_amount", "discount_rate", "sales_amount", "profit_ratio"]:
        m[c] = pd.to_numeric(m[c], errors="coerce")

    # Shipping days (optional KPI)
    m["shipping_days"] = (m["ship_date"] - m["order_date"]).dt.days.astype("Int64")

    # Select final columns
    order_mart = m[[
        "order_id",
        "order_item_id",
        "order_status",
        "shipping_mode",
        "order_date_key",
        "order_date",
        "ship_date_key",
        "ship_date",
        "product_key",
        "product_id",
        "product_name",
        "category_name",
        "label",
        "list_price",
        "customer_key",
        "customer_id",
        "customer_segment",
        "customer_city",
        "customer_state",
        "customer_country",
        "market",
        "order_qty",
        "unit_price",
        "discount_amount",
        "discount_rate",
        "sales_amount",
        "profit_ratio",
        "shipping_days",
    ]].copy()

    checks.append(CheckResult(
        name="order_mart_rowcount_gt_0",
        passed=(len(order_mart) > 0),
        details={"rows": int(len(order_mart))}
    ))

    out_path = PATHS.DWH_MART_DIR / "order_mart.csv"
    write_csv(order_mart, out_path)

    report_path = write_quality_report(
        report_name="order_mart_report",
        checks=checks,
        profile={
            "rows": int(len(order_mart)),
            "min_order_date": str(order_mart["order_date"].min()) if not order_mart["order_date"].isna().all() else None,
            "max_order_date": str(order_mart["order_date"].max()) if not order_mart["order_date"].isna().all() else None,
            "avg_shipping_days": float(pd.to_numeric(order_mart["shipping_days"], errors="coerce").mean()),
            "total_sales_amount": float(pd.to_numeric(order_mart["sales_amount"], errors="coerce").sum()),
        },
    )

    print("✅ order_mart built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(order_mart)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
