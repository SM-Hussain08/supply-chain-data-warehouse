"""
scripts/demo/apply_incremental_append.py

Appends incremental staging data (held back in data/staging_incremental/)
into the active data/staging/ CSVs for demo purposes.

Prevents double-append using a marker file:
- data/staging/.incremental_applied

Run:
python -m scripts.demo.apply_incremental_append
"""

from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv


TRANSACTION_TABLES = [
    "orders.csv",
    "order_items.csv",
    "purchase_orders.csv",
    "purchase_order_items.csv",
]


def main() -> None:
    staging_dir: Path = PATHS.STAGING_DIR
    data_dir: Path = staging_dir.parent
    incr_dir: Path = data_dir / "staging_incremental"

    marker = staging_dir / ".incremental_applied"
    ensure_dir(staging_dir)
    ensure_dir(PATHS.QUALITY_DIR)

    if marker.exists():
        print("⚠️ Incremental already applied (marker exists). No changes made.")
        print(f"Marker: {marker}")
        return

    if not incr_dir.exists():
        raise FileNotFoundError(f"Incremental dir not found: {incr_dir}")

    appended_summary = []

    for fname in TRANSACTION_TABLES:
        base_path = staging_dir / fname
        incr_path = incr_dir / fname

        if not base_path.exists():
            raise FileNotFoundError(f"Active staging file missing: {base_path}")
        if not incr_path.exists():
            print(f"⏭️ Missing incremental file, skipping: {incr_path}")
            continue

        base_df = read_csv(base_path)
        incr_df = read_csv(incr_path)

        before = len(base_df)
        add = len(incr_df)

        if add == 0:
            print(f"⏭️ Incremental empty, skipping: {fname}")
            appended_summary.append({"file": fname, "before": before, "added": 0, "after": before})
            continue

        combined = pd.concat([base_df, incr_df], ignore_index=True)

        # Drop duplicates if an ID column exists
        id_candidates = {
            "orders.csv": "order_id",
            "order_items.csv": "order_item_id",
            "purchase_orders.csv": "purchase_order_id",
            "purchase_order_items.csv": "purchase_order_item_id",
        }
        id_col = id_candidates.get(fname)
        if id_col in combined.columns:
            combined = combined.drop_duplicates(subset=[id_col], keep="first")

        after = len(combined)
        write_csv(combined, base_path)

        print(f"✅ Appended {fname}: before={before}, added={add}, after={after}")
        appended_summary.append({"file": fname, "before": before, "added": add, "after": after})

    # Create marker
    marker.write_text(f"incremental_applied_at={datetime.utcnow().isoformat()}Z\n", encoding="utf-8")

    # Write demo report
    report = {
        "applied_at_utc": datetime.utcnow().isoformat() + "Z",
        "staging_dir": str(staging_dir),
        "incremental_dir": str(incr_dir),
        "files": appended_summary,
        "marker": str(marker),
    }
    report_path = PATHS.QUALITY_DIR / "demo_incremental_append_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("✅ Incremental append complete.")
    print(f"Report: {report_path}")
    print(f"Marker created: {marker}")


if __name__ == "__main__":
    main()
