"""
scripts/dwh/build_fact_inventory_snapshot.py

Build fact_inventory_snapshot from:
- staging/inventory.csv
- dwh/dim_product.csv
- dwh/dim_warehouse.csv
- dwh/dim_date.csv

Grain:
- one row per (snapshot_date_key, product_key, warehouse_key)

Snapshot date:
- Uses today's date (pipeline run date) for snapshot_date_key.

Output:
- data/dwh/fact_inventory_snapshot.csv

Run:
python -m scripts.dwh.build_fact_inventory_snapshot
"""

from __future__ import annotations

from datetime import date, datetime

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


REQUIRED_INVENTORY_COLS = [
    "inventory_id",
    "product_id",
    "warehouse_id",
    "quantity_on_hand",
    "reorder_point",
    "reorder_quantity",
    "last_restock_date",
]


def _to_int(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    return s.round().astype("Int64")


def _today_date_key() -> int:
    return int(date.today().strftime("%Y%m%d"))


def _compute_days_since_last_restock(last_restock_series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(last_restock_series, errors="coerce")
    today = pd.Timestamp(date.today())
    days = (today - dt).dt.days
    return days.astype("Int64")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    # --- Load inputs ---
    inventory = read_csv(PATHS.STAGING_DIR / "inventory.csv")
    dim_product = read_csv(PATHS.DWH_DIR / "dim_product.csv")
    dim_warehouse = read_csv(PATHS.DWH_DIR / "dim_warehouse.csv")
    dim_date = read_csv(PATHS.DWH_DIR / "dim_date.csv")

    checks: list[CheckResult] = []

    # --- Validate required columns ---
    checks.append(check_required_columns(inventory, REQUIRED_INVENTORY_COLS, "inventory_required_columns"))

    # Inventory PK uniqueness (inventory_id should be unique)
    checks.append(check_primary_key_unique(inventory, ["inventory_id"], "inventory_pk_unique", allow_nulls=False))

    # --- Clean numeric fields ---
    for c in ["quantity_on_hand", "reorder_point", "reorder_quantity"]:
        if c in inventory.columns:
            inventory[c] = _to_int(inventory[c])

    checks.append(check_non_negative(inventory, ["quantity_on_hand", "reorder_point", "reorder_quantity"], "inventory_non_negative"))

    # --- Map natural keys -> surrogate keys ---
    # product_id -> product_key
    prod_map = dim_product[["product_id", "product_key"]].copy()
    wh_map = dim_warehouse[["warehouse_id", "warehouse_key"]].copy()

    # FK integrity checks against dims (natural keys)
    checks.append(
        check_foreign_key_integrity(
            child_df=inventory, child_col="product_id",
            parent_df=dim_product, parent_col="product_id",
            check_name="inventory_product_id_fk_to_dim_product",
            allow_nulls=False
        )
    )
    checks.append(
        check_foreign_key_integrity(
            child_df=inventory, child_col="warehouse_id",
            parent_df=dim_warehouse, parent_col="warehouse_id",
            check_name="inventory_warehouse_id_fk_to_dim_warehouse",
            allow_nulls=False
        )
    )

    fact = inventory.merge(prod_map, how="left", on="product_id").merge(wh_map, how="left", on="warehouse_id")

    # --- Snapshot date_key ---
    snapshot_date_key = _today_date_key()

    # The snapshot is always stamped with the current run date. Ensure that
    # date is present in the calendar dimension before validating the FK.
    date_exists = bool((dim_date["date_key"] == snapshot_date_key).any())
    if not date_exists:
        today_dt = pd.to_datetime(date.today())
        new_row = pd.DataFrame([{
            "date_key": snapshot_date_key,
            "full_date": today_dt,
            "year": int(today_dt.year),
            "quarter": int(((today_dt.month - 1) // 3) + 1),
            "month": int(today_dt.month),
            "day": int(today_dt.day),
            "week": int(today_dt.isocalendar().week),
        }])
        dim_date = (
            pd.concat([dim_date, new_row], ignore_index=True)
            .drop_duplicates(subset=["date_key"])
            .sort_values("date_key")
            .reset_index(drop=True)
        )
        write_csv(dim_date, PATHS.DWH_DIR / "dim_date.csv")
        date_exists = True

    checks.append(
        CheckResult(
            name="snapshot_date_key_exists_in_dim_date",
            passed=date_exists,
            details={"snapshot_date_key": snapshot_date_key, "exists": date_exists},
        )
    )

    fact["snapshot_date_key"] = snapshot_date_key

    # --- Derived measures ---
    fact["days_since_last_restock"] = _compute_days_since_last_restock(fact["last_restock_date"])
    fact["is_below_reorder_point"] = (fact["quantity_on_hand"] < fact["reorder_point"]).astype("Int64")

    # --- Select final columns ---
    fact_inventory_snapshot = fact[[
        "snapshot_date_key",
        "product_key",
        "warehouse_key",
        "quantity_on_hand",
        "reorder_point",
        "reorder_quantity",
        "days_since_last_restock",
        "is_below_reorder_point",
    ]].copy()

    # Remove rows where keys didn't map (should not happen if FK checks pass)
    fact_inventory_snapshot = fact_inventory_snapshot.dropna(subset=["product_key", "warehouse_key"]).copy()

    # Enforce PK uniqueness on the fact grain
    checks.append(
        check_primary_key_unique(
            fact_inventory_snapshot,
            ["snapshot_date_key", "product_key", "warehouse_key"],
            "fact_inventory_snapshot_pk_unique",
            allow_nulls=False,
        )
    )

    # Final sanity check
    checks.append(
        CheckResult(
            name="fact_inventory_snapshot_rowcount_gt_0",
            passed=(len(fact_inventory_snapshot) > 0),
            details={"rows": int(len(fact_inventory_snapshot))},
        )
    )

    out_path = PATHS.DWH_DIR / "fact_inventory_snapshot.csv"
    write_csv(fact_inventory_snapshot, out_path)

    report_path = write_quality_report(
        report_name="fact_inventory_snapshot_report",
        checks=checks,
        profile={
            "rows": int(len(fact_inventory_snapshot)),
            "snapshot_date_key": snapshot_date_key,
            "below_reorder_count": int(fact_inventory_snapshot["is_below_reorder_point"].sum(skipna=True)),
        },
    )

    print("✅ fact_inventory_snapshot built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(fact_inventory_snapshot)}")
    print(f"Snapshot date_key: {snapshot_date_key}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
