"""
scripts/demo/tweak_inventory_for_demo.py

Modifies data/staging/inventory.csv to create visible inventory KPI changes
for demo purposes (low stock lines, reorder urgency, risk).

It will:
- select N inventory rows
- set quantity_on_hand to max(reorder_point - delta, 0)
- write back inventory.csv
- create a report at data/quality/demo_inventory_tweak_report.json

Run:
python -m scripts.demo.tweak_inventory_for_demo
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv


@dataclass
class TweakRow:
    inventory_id: str
    product_id: str
    warehouse_id: str
    quantity_before: int
    reorder_point: int
    quantity_after: int


def main() -> None:
    random.seed(42)

    staging_dir: Path = PATHS.STAGING_DIR
    inv_path = staging_dir / "inventory.csv"

    ensure_dir(PATHS.QUALITY_DIR)

    if not inv_path.exists():
        raise FileNotFoundError(f"Missing active staging inventory file: {inv_path}")

    df = read_csv(inv_path)

    required = {"inventory_id", "product_id", "warehouse_id", "quantity_on_hand", "reorder_point"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"inventory.csv missing required columns: {sorted(missing)}")

    # parameters for demo
    N = 25          # number of inventory lines to tweak
    delta = 10      # how far below reorder point to push

    # clean numeric columns
    df["quantity_on_hand"] = pd.to_numeric(df["quantity_on_hand"], errors="coerce").round().astype("Int64")
    df["reorder_point"] = pd.to_numeric(df["reorder_point"], errors="coerce").round().astype("Int64")

    valid_idx = df.dropna(subset=["quantity_on_hand", "reorder_point"]).index.tolist()
    if len(valid_idx) == 0:
        raise ValueError("No valid rows found to tweak (quantity_on_hand/reorder_point all null).")

    pick = random.sample(valid_idx, k=min(N, len(valid_idx)))

    tweaks: list[TweakRow] = []
    for i in pick:
        inv_id = str(df.at[i, "inventory_id"])
        prod = str(df.at[i, "product_id"])
        wh = str(df.at[i, "warehouse_id"])
        q_before = int(df.at[i, "quantity_on_hand"])
        rp = int(df.at[i, "reorder_point"])

        q_after = max(rp - delta, 0)
        df.at[i, "quantity_on_hand"] = q_after

        tweaks.append(
            TweakRow(
                inventory_id=inv_id,
                product_id=prod,
                warehouse_id=wh,
                quantity_before=q_before,
                reorder_point=rp,
                quantity_after=q_after,
            )
        )

    # Write back
    write_csv(df, inv_path)

    report = {
        "tweaked_at_utc": datetime.utcnow().isoformat() + "Z",
        "inventory_path": str(inv_path),
        "num_rows_tweaked": len(tweaks),
        "delta_below_reorder_point": delta,
        "rows": [asdict(t) for t in tweaks],
        "note": "Re-run the pipeline scripts (facts + marts) after this to update Streamlit dashboard KPIs.",
    }

    report_path = PATHS.QUALITY_DIR / "demo_inventory_tweak_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("✅ Inventory tweak complete.")
    print(f"Updated: {inv_path}")
    print(f"Rows tweaked: {len(tweaks)}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
