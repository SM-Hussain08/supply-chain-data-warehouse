"""
scripts/dwh/build_inventory_management_mart.py (REVISED)

Build an inventory-focused denormalized mart for Streamlit dashboards.

Mart grain:
- (snapshot_date_key, product_key, warehouse_key)

Inputs:
- data/dwh/fact_inventory_snapshot.csv
- data/dwh/dim_date.csv
- data/dwh/dim_product.csv
- data/dwh/dim_warehouse.csv
- data/dwh/dim_supplier.csv
- data/staging/product_supplier.csv   (to attach primary supplier info)

Output:
- data/dwh_mart/inventory_management_mart.csv

Run:
python -m scripts.dwh.build_inventory_management_mart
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


REQ_INV_COLS = [
    "snapshot_date_key",
    "product_key",
    "warehouse_key",
    "quantity_on_hand",
    "reorder_point",
    "reorder_quantity",
    "days_since_last_restock",
    "is_below_reorder_point",
]


def _to_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _to_int(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").round().astype("Int64")


def stock_status(qty_on_hand: float, reorder_point: float) -> str:
    """
    Simple, explainable inventory health rule:
    - LOW if qty < reorder_point
    - OK if reorder_point <= qty <= 2*reorder_point
    - OVERSTOCK if qty > 2*reorder_point
    """
    if pd.isna(qty_on_hand) or pd.isna(reorder_point):
        return "UNKNOWN"
    if qty_on_hand < reorder_point:
        return "LOW"
    if qty_on_hand > 2 * reorder_point:
        return "OVERSTOCK"
    return "OK"


def staleness_bucket(days: float) -> str:
    if pd.isna(days):
        return "UNKNOWN"
    if days <= 30:
        return "0-30 days"
    if days <= 60:
        return "31-60 days"
    if days <= 90:
        return "61-90 days"
    return "90+ days"


def main() -> None:
    ensure_dir(PATHS.DWH_MART_DIR)

    inv = read_csv(PATHS.DWH_DIR / "fact_inventory_snapshot.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")
    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_warehouse = read_csv(PATHS.DWH_DIR / "dim_warehouse.csv")
    dim_supplier = read_csv(PATHS.DWH_DIR / "dim_supplier.csv")

    # Staging table used for primary supplier mapping
    prod_supp = read_csv(PATHS.STAGING_DIR / "product_supplier.csv")

    checks: list[CheckResult] = []

    # Required cols
    checks.append(check_required_columns(inv, REQ_INV_COLS, "inv_required_cols"))

    # Grain uniqueness
    checks.append(
        check_primary_key_unique(
            inv,
            ["snapshot_date_key", "product_key", "warehouse_key"],
            "inv_fact_grain_unique",
            allow_nulls=False,
        )
    )

    # --- Clean numeric types ---
    inv["quantity_on_hand"] = _to_int(inv["quantity_on_hand"])
    inv["reorder_point"] = _to_int(inv["reorder_point"])
    inv["reorder_quantity"] = _to_int(inv["reorder_quantity"])
    inv["days_since_last_restock"] = _to_int(inv["days_since_last_restock"])
    inv["is_below_reorder_point"] = _to_int(inv["is_below_reorder_point"])

    # --- Attach snapshot_date as real date ---
    dsmall = dim_date[["date_key", "full_date"]].copy()
    mart = inv.merge(
        dsmall.rename(columns={"date_key": "snapshot_date_key", "full_date": "snapshot_date"}),
        how="left",
        on="snapshot_date_key",
    )

    # --- Attach product + warehouse descriptive fields ---
    mart = mart.merge(
        dim_product[["product_key", "product_id", "product_name", "category_name", "label", "list_price"]],
        how="left",
        on="product_key",
    ).merge(
        dim_warehouse[["warehouse_key", "warehouse_id", "warehouse_name", "warehouse_city", "warehouse_state", "warehouse_country"]],
        how="left",
        on="warehouse_key",
    )

    mart["list_price"] = _to_float(mart["list_price"])

    # --- Primary supplier mapping (NO date windows) ---
    # prod_supp has product_id (natural key) so we join via dim_product.product_id
    # Strategy:
    # 1) Prefer is_primary_supplier == True
    # 2) If none, pick the supplier row with minimum lead_time_days (best supplier)
    if "is_primary_supplier" in prod_supp.columns:
        prod_supp["is_primary_supplier"] = prod_supp["is_primary_supplier"].astype(str).str.strip().str.lower()
        primary = prod_supp[prod_supp["is_primary_supplier"].isin(["true", "1", "yes", "y"])].copy()
    else:
        primary = prod_supp.iloc[0:0].copy()

    if len(primary) == 0:
        # fallback: choose min lead_time_days per product_id
        prod_supp["lead_time_days"] = pd.to_numeric(prod_supp.get("lead_time_days"), errors="coerce")
        fallback = (
            prod_supp.sort_values(["product_id", "lead_time_days"], ascending=[True, True])
            .drop_duplicates(subset=["product_id"], keep="first")
        )
        prod_supplier_pick = fallback[["product_id", "supplier_id"]].copy()
        supplier_pick_method = "min_lead_time_fallback"
    else:
        # if multiple primaries exist, pick first
        prod_supplier_pick = primary.drop_duplicates(subset=["product_id"], keep="first")[["product_id", "supplier_id"]].copy()
        supplier_pick_method = "is_primary_supplier"

    mart = mart.merge(
        prod_supplier_pick,
        how="left",
        on="product_id",
    ).merge(
        dim_supplier[["supplier_id", "supplier_key", "supplier_name", "supplier_rating"]],
        how="left",
        on="supplier_id",
    )

    # --- Derived KPIs (stable, always useful) ---
    mart["inventory_value"] = _to_float(mart["quantity_on_hand"]) * _to_float(mart["list_price"])

    mart["stock_status"] = mart.apply(
        lambda r: stock_status(r["quantity_on_hand"], r["reorder_point"]),
        axis=1,
    )

    # reorder urgency: how many units needed to reach reorder point (0 if not below)
    mart["reorder_urgency"] = (mart["reorder_point"] - mart["quantity_on_hand"]).fillna(0)
    mart.loc[mart["reorder_urgency"] < 0, "reorder_urgency"] = 0
    mart["reorder_urgency"] = _to_int(mart["reorder_urgency"])

    mart["restock_staleness_bucket"] = mart["days_since_last_restock"].apply(staleness_bucket)

    # A simple, explainable risk score:
    # High weight for being below reorder point + some weight for staleness + urgency
    staleness_days = pd.to_numeric(mart["days_since_last_restock"], errors="coerce").fillna(0)
    mart["reorder_risk_score"] = (
        mart["is_below_reorder_point"].fillna(0) * 100
        + mart["reorder_urgency"].fillna(0) * 1
        + (staleness_days / 10.0)
    )

    # --- Final column set (dashboard friendly) ---
    final_cols = [
        "snapshot_date_key",
        "snapshot_date",

        "product_key",
        "product_id",
        "product_name",
        "category_name",
        "label",
        "list_price",

        "warehouse_key",
        "warehouse_id",
        "warehouse_name",
        "warehouse_city",
        "warehouse_state",
        "warehouse_country",

        "quantity_on_hand",
        "reorder_point",
        "reorder_quantity",
        "days_since_last_restock",

        "inventory_value",
        "stock_status",
        "restock_staleness_bucket",
        "reorder_urgency",
        "is_below_reorder_point",
        "reorder_risk_score",

        "supplier_key",
        "supplier_id",
        "supplier_name",
        "supplier_rating",
    ]

    inventory_mart = mart[final_cols].copy()

    # Checks
    checks.append(
        check_primary_key_unique(
            inventory_mart,
            ["snapshot_date_key", "product_key", "warehouse_key"],
            "inventory_mart_pk_unique",
            allow_nulls=False,
        )
    )
    checks.append(
        CheckResult(
            name="inventory_mart_rowcount_gt_0",
            passed=(len(inventory_mart) > 0),
            details={"rows": int(len(inventory_mart))},
        )
    )

    out_path = PATHS.DWH_MART_DIR / "inventory_management_mart.csv"
    write_csv(inventory_mart, out_path)

    report_path = write_quality_report(
        report_name="inventory_management_mart_report",
        checks=checks,
        profile={
            "rows": int(len(inventory_mart)),
            "snapshot_date_key": int(inventory_mart["snapshot_date_key"].max()),
            "supplier_pick_method": supplier_pick_method,
            "low_stock_rows": int((inventory_mart["stock_status"] == "LOW").sum()),
            "total_inventory_value": float(pd.to_numeric(inventory_mart["inventory_value"], errors="coerce").sum()),
        },
    )

    print("✅ inventory_management_mart (revised) built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(inventory_mart)}")
    print(f"Supplier pick method: {supplier_pick_method}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
