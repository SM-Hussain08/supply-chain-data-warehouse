"""
scripts/dwh/build_fact_purchase_order_line.py

Build fact_purchase_order_line from:
- staging/purchase_orders.csv
- staging/purchase_order_items.csv
- dwh/dim_product.csv
- dwh/dim_supplier.csv
- dwh/dim_date.csv

Grain:
- one row per purchase_order_item_id

Output:
- data/dwh/fact_purchase_order_line.csv

Run:
python -m scripts.dwh.build_fact_purchase_order_line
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

REQUIRED_PO_COLS = [
    "purchase_order_id",
    "supplier_id",
    "purchase_order_date",
    "expected_delivery_date",
    "actual_delivery_date",
    "purchase_order_status",
    "total_amount",
]

REQUIRED_PO_ITEMS_COLS = [
    "purchase_order_item_id",
    "purchase_order_id",
    "product_id",
    "quantity_ordered",
    "unit_cost",
    "quantity_received",
    "total_cost",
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

    po = read_csv(PATHS.STAGING_DIR / "purchase_orders.csv")
    poi = read_csv(PATHS.STAGING_DIR / "purchase_order_items.csv")

    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_supplier = read_csv(PATHS.DWH_DIR / "dim_supplier.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")

    checks: list[CheckResult] = []

    # Required columns
    checks.append(check_required_columns(po, REQUIRED_PO_COLS, "purchase_orders_required_columns"))
    checks.append(check_required_columns(poi, REQUIRED_PO_ITEMS_COLS, "purchase_order_items_required_columns"))

    # PK uniqueness
    checks.append(check_primary_key_unique(po, ["purchase_order_id"], "purchase_orders_pk_unique", allow_nulls=False))
    checks.append(check_primary_key_unique(poi, ["purchase_order_item_id"], "purchase_order_items_pk_unique", allow_nulls=False))

    # Clean strings
    for col in ["purchase_order_id", "supplier_id", "purchase_order_status"]:
        if col in po.columns:
            po[col] = po[col].astype(str).str.strip()

    for col in ["purchase_order_item_id", "purchase_order_id", "product_id"]:
        if col in poi.columns:
            poi[col] = poi[col].astype(str).str.strip()

    # Numeric conversions
    for c in ["quantity_ordered", "quantity_received"]:
        poi[c] = _to_int(poi[c])

    for c in ["unit_cost", "total_cost"]:
        poi[c] = _to_float(poi[c])

    checks.append(check_non_negative(poi, ["quantity_ordered", "quantity_received"], "po_item_qty_non_negative"))
    checks.append(check_non_negative(poi, ["unit_cost", "total_cost"], "po_costs_non_negative"))

    # Date keys
    po["po_date_key"] = _to_date_key(po["purchase_order_date"])
    po["expected_date_key"] = _to_date_key(po["expected_delivery_date"])
    po["actual_date_key"] = _to_date_key(po["actual_delivery_date"])

    # FK integrity checks (natural keys)
    checks.append(
        check_foreign_key_integrity(
            child_df=poi, child_col="purchase_order_id",
            parent_df=po, parent_col="purchase_order_id",
            check_name="poi_purchase_order_id_fk_to_po",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=po, child_col="supplier_id",
            parent_df=dim_supplier, parent_col="supplier_id",
            check_name="po_supplier_id_fk_to_dim_supplier",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=poi, child_col="product_id",
            parent_df=dim_product, parent_col="product_id",
            check_name="poi_product_id_fk_to_dim_product",
            allow_nulls=False,
        )
    )

    # Date FK integrity
    checks.append(
        check_foreign_key_integrity(
            child_df=po, child_col="po_date_key",
            parent_df=dim_date, parent_col="date_key",
            check_name="po_date_key_fk_to_dim_date",
            allow_nulls=False,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=po, child_col="expected_date_key",
            parent_df=dim_date, parent_col="date_key",
            check_name="expected_date_key_fk_to_dim_date",
            allow_nulls=True,
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=po, child_col="actual_date_key",
            parent_df=dim_date, parent_col="date_key",
            check_name="actual_date_key_fk_to_dim_date",
            allow_nulls=True,
        )
    )

    # Join PO + POI
    merged = poi.merge(
        po[[
            "purchase_order_id", "supplier_id",
            "po_date_key", "expected_date_key", "actual_date_key",
            "purchase_order_status"
        ]],
        how="left",
        on="purchase_order_id",
    )

    # Map surrogate keys
    merged = merged.merge(
        dim_product[["product_id", "product_key"]],
        how="left",
        on="product_id",
    ).merge(
        dim_supplier[["supplier_id", "supplier_key"]],
        how="left",
        on="supplier_id",
    )

    # Lead time days (actual - po date) if both exist
    po_dt = pd.to_datetime(merged["po_date_key"].astype("Int64").astype(str), errors="coerce", format="%Y%m%d")
    act_dt = pd.to_datetime(merged["actual_date_key"].astype("Int64").astype(str), errors="coerce", format="%Y%m%d")
    merged["lead_time_days"] = (act_dt - po_dt).dt.days.astype("Int64")

    # Build fact
    fact = pd.DataFrame({
        "po_date_key": merged["po_date_key"].astype("Int64"),
        "expected_delivery_date_key": merged["expected_date_key"].astype("Int64"),
        "actual_delivery_date_key": merged["actual_date_key"].astype("Int64"),
        "product_key": merged["product_key"].astype("Int64"),
        "supplier_key": merged["supplier_key"].astype("Int64"),
        "purchase_order_id": merged["purchase_order_id"],
        "purchase_order_item_id": merged["purchase_order_item_id"],
        "purchase_order_status": merged["purchase_order_status"],
        "quantity_ordered": merged["quantity_ordered"].astype("Int64"),
        "quantity_received": merged["quantity_received"].astype("Int64"),
        "unit_cost": merged["unit_cost"],
        "total_cost": merged["total_cost"],
        "lead_time_days": merged["lead_time_days"].astype("Int64"),
    })

    # Drop rows missing core keys
    fact = fact.dropna(subset=["po_date_key", "product_key", "supplier_key"]).copy()

    # Grain uniqueness
    checks.append(check_primary_key_unique(fact, ["purchase_order_item_id"], "fact_purchase_order_line_pk_unique", allow_nulls=False))

    checks.append(
        CheckResult(
            name="fact_purchase_order_line_rowcount_gt_0",
            passed=(len(fact) > 0),
            details={"rows": int(len(fact))},
        )
    )

    out_path = PATHS.DWH_DIR / "fact_purchase_order_line.csv"
    write_csv(fact, out_path)

    report_path = write_quality_report(
        report_name="fact_purchase_order_line_report",
        checks=checks,
        profile={
            "rows": int(len(fact)),
            "null_actual_delivery": int(fact["actual_delivery_date_key"].isna().sum()),
            "avg_lead_time_days": float(pd.to_numeric(fact["lead_time_days"], errors="coerce").mean()),
        },
    )

    print("✅ fact_purchase_order_line built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(fact)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
