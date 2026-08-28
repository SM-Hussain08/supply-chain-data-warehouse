"""
scripts/dwh/build_fact_sales_order_line.py

Build fact_sales_order_line from:
- staging/orders.csv
- staging/order_items.csv
- dwh/dim_product.csv
- dwh/dim_customer.csv
- dwh/dim_date.csv

Grain:
- one row per order_item_id

Output:
- data/dwh/fact_sales_order_line.csv

Run:
python -m scripts.dwh.build_fact_sales_order_line
"""

from __future__ import annotations

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv
from scripts.common.utils_quality import (
    CheckResult,
    check_required_columns,
    check_primary_key_unique,
    check_foreign_key_integrity,
    check_non_negative,
    write_quality_report,
)

REQUIRED_ORDERS_COLS = [
    "order_id",
    "order_customer_id",
    "order_date",
    "shipping_date",
    "shipping_mode",
    "order_status",
]

REQUIRED_ORDER_ITEMS_COLS = [
    "order_item_id",
    "order_id",
    "order_item_cardprod_id",
    "order_item_quantity",
    "order_item_product_price",
    "order_item_discount",
    "order_item_discount_rate",
    "order_item_total_amount",
    "order_item_profit_ratio",
    "sales",
]


def _to_int(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    return s.round().astype("Int64")


def _to_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _to_date_key(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, errors="coerce")
    return dt.dt.strftime("%Y%m%d").astype("Int64")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    orders = read_csv(PATHS.STAGING_DIR / "orders.csv")
    order_items = read_csv(PATHS.STAGING_DIR / "order_items.csv")

    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_customer = read_csv(PATHS.DWH_DIR / "dim_customer.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")

    checks: list[CheckResult] = []

    # --- Required columns ---
    checks.append(check_required_columns(orders, REQUIRED_ORDERS_COLS, "orders_required_columns"))
    checks.append(check_required_columns(order_items, REQUIRED_ORDER_ITEMS_COLS, "order_items_required_columns"))

    # --- PK uniqueness ---
    checks.append(check_primary_key_unique(orders, ["order_id"], "orders_pk_unique", allow_nulls=False))
    checks.append(check_primary_key_unique(order_items, ["order_item_id"], "order_items_pk_unique", allow_nulls=False))

    # --- Clean strings ---
    for col in ["order_id", "order_customer_id", "shipping_mode", "order_status"]:
        if col in orders.columns:
            orders[col] = orders[col].astype(str).str.strip()

    for col in ["order_item_id", "order_id", "order_item_cardprod_id"]:
        if col in order_items.columns:
            order_items[col] = order_items[col].astype(str).str.strip()

    # --- Numeric conversions ---
    order_items["order_item_quantity"] = _to_int(order_items["order_item_quantity"])
    for c in [
        "order_item_product_price",
        "order_item_discount",
        "order_item_discount_rate",
        "order_item_total_amount",
        "order_item_profit_ratio",
        "sales",
    ]:
        order_items[c] = _to_float(order_items[c])

    checks.append(check_non_negative(order_items, ["order_item_quantity"], "order_item_qty_non_negative"))
    checks.append(check_non_negative(order_items, ["sales"], "sales_non_negative"))

    # --- Date keys ---
    orders["order_date_key"] = _to_date_key(orders["order_date"])
    orders["ship_date_key"] = _to_date_key(orders["shipping_date"])

    # --- FK integrity (natural keys) ---
    checks.append(
        check_foreign_key_integrity(
            child_df=order_items, child_col="order_id",
            parent_df=orders, parent_col="order_id",
            check_name="order_items_order_id_fk_to_orders",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=orders, child_col="order_customer_id",
            parent_df=dim_customer, parent_col="customer_id",
            check_name="orders_customer_id_fk_to_dim_customer",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=order_items, child_col="order_item_cardprod_id",
            parent_df=dim_product, parent_col="product_id",
            check_name="order_items_product_id_fk_to_dim_product",
            allow_nulls=False,
        )
    )

    # Ensure order_date_key exists in dim_date (ship_date_key may be null)
    checks.append(
        check_foreign_key_integrity(
            child_df=orders, child_col="order_date_key",
            parent_df=dim_date, parent_col="date_key",
            check_name="orders_order_date_key_fk_to_dim_date",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=orders, child_col="ship_date_key",
            parent_df=dim_date, parent_col="date_key",
            check_name="orders_ship_date_key_fk_to_dim_date",
            allow_nulls=True,
        )
    )

    # --- Join orders + order_items ---
    merged = order_items.merge(
        orders[["order_id", "order_customer_id", "order_date_key", "ship_date_key", "shipping_mode", "order_status"]],
        how="left",
        on="order_id",
    )

    # --- Map to surrogate keys ---
    merged = merged.merge(
        dim_product[["product_id", "product_key"]],
        how="left",
        left_on="order_item_cardprod_id",
        right_on="product_id",
    ).merge(
        dim_customer[["customer_id", "customer_key"]],
        how="left",
        left_on="order_customer_id",
        right_on="customer_id",
    )

    # --- Pick best sales_amount ---
    # Prefer 'sales' if present and not null; fallback to order_item_total_amount
    merged["sales_amount"] = merged["sales"]
    merged.loc[merged["sales_amount"].isna(), "sales_amount"] = merged["order_item_total_amount"]

    # --- Build fact ---
    fact = pd.DataFrame({
        "order_date_key": merged["order_date_key"].astype("Int64"),
        "ship_date_key": merged["ship_date_key"].astype("Int64"),
        "product_key": merged["product_key"].astype("Int64"),
        "customer_key": merged["customer_key"].astype("Int64"),
        "order_id": merged["order_id"],
        "order_item_id": merged["order_item_id"],
        "order_status": merged["order_status"],
        "shipping_mode": merged["shipping_mode"],
        "order_qty": merged["order_item_quantity"].astype("Int64"),
        "unit_price": merged["order_item_product_price"],
        "discount_amount": merged["order_item_discount"],
        "discount_rate": merged["order_item_discount_rate"],
        "sales_amount": merged["sales_amount"],
        "profit_ratio": merged["order_item_profit_ratio"],
    })

    # Drop rows with missing surrogate keys (should not happen if FK checks pass)
    fact = fact.dropna(subset=["order_date_key", "product_key", "customer_key"]).copy()

    # Enforce uniqueness of grain
    checks.append(check_primary_key_unique(fact, ["order_item_id"], "fact_sales_order_line_pk_unique", allow_nulls=False))

    checks.append(
        CheckResult(
            name="fact_sales_order_line_rowcount_gt_0",
            passed=(len(fact) > 0),
            details={"rows": int(len(fact))},
        )
    )

    out_path = PATHS.DWH_DIR / "fact_sales_order_line.csv"
    write_csv(fact, out_path)

    report_path = write_quality_report(
        report_name="fact_sales_order_line_report",
        checks=checks,
        profile={
            "rows": int(len(fact)),
            "null_ship_date": int(fact["ship_date_key"].isna().sum()),
        },
    )

    print("✅ fact_sales_order_line built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(fact)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
