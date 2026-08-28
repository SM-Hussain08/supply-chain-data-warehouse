"""
scripts/demo/reserve_incremental_split.py

One-time demo setup:
- Reads staging CSVs from data/staging/
- Creates:
    data/staging_base/         (initial/base dataset)
    data/staging_incremental/  (held-back incremental dataset)

Splits transactional tables by date:
- orders.csv (by order_date)
- order_items.csv (by order_id in incremental orders)
- purchase_orders.csv (by purchase_order_date)
- purchase_order_items.csv (by purchase_order_id in incremental POs)

All other staging tables are copied into staging_base (incremental is empty for them).

Run:
python -m scripts.demo.reserve_incremental_split
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Tuple

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv


@dataclass
class SplitStats:
    table: str
    base_rows: int
    incremental_rows: int
    method: str
    notes: str = ""


def _parse_dt(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce")


def _split_by_date_quantile(
    df: pd.DataFrame,
    date_col: str,
    holdout_pct: float,
) -> Tuple[pd.DataFrame, pd.DataFrame, str]:
    """
    Split df into base vs incremental using a quantile cutoff on date_col.
    Rows strictly AFTER the cutoff date go to incremental.

    Returns: base_df, incr_df, info_str
    """
    if date_col not in df.columns:
        return df.copy(), df.iloc[0:0].copy(), f"date_col_missing:{date_col}"

    dts = _parse_dt(df[date_col])
    valid = dts.dropna()

    if valid.empty:
        return df.copy(), df.iloc[0:0].copy(), f"no_valid_dates_in:{date_col}"

    # quantile cutoff (e.g., holdout 15% => cutoff at 85th percentile)
    q = max(0.0, min(1.0, 1.0 - holdout_pct))
    cutoff = valid.quantile(q)

    mask_incr = dts > cutoff
    base_df = df[~mask_incr].copy()
    incr_df = df[mask_incr].copy()

    return base_df, incr_df, f"quantile_cutoff={q:.2f}, cutoff_date={cutoff.date()}"


def main() -> None:
    holdout_pct = 0.15  # 15% held back for demo
    staging_dir: Path = PATHS.STAGING_DIR
    data_dir: Path = staging_dir.parent

    staging_base = data_dir / "staging_base"
    staging_incr = data_dir / "staging_incremental"

    ensure_dir(staging_base)
    ensure_dir(staging_incr)
    ensure_dir(PATHS.QUALITY_DIR)

    # Load the four key tables
    orders_path = staging_dir / "orders.csv"
    order_items_path = staging_dir / "order_items.csv"
    po_path = staging_dir / "purchase_orders.csv"
    poi_path = staging_dir / "purchase_order_items.csv"

    if not orders_path.exists() or not order_items_path.exists() or not po_path.exists() or not poi_path.exists():
        raise FileNotFoundError(
            "Missing one or more required staging CSVs. Make sure you ran:\n"
            "python -m scripts.staging.export_clean_excel_to_staging_csv\n"
            "Required:\n"
            f"- {orders_path}\n- {order_items_path}\n- {po_path}\n- {poi_path}\n"
        )

    orders = read_csv(orders_path)
    order_items = read_csv(order_items_path)
    pos = read_csv(po_path)
    pois = read_csv(poi_path)

    stats: list[SplitStats] = []

    # 1) Split orders by order_date
    orders_base, orders_incr, info = _split_by_date_quantile(orders, "order_date", holdout_pct)
    stats.append(SplitStats("orders.csv", len(orders_base), len(orders_incr), "date_quantile", info))

    # 2) Split order_items based on incremental order_ids
    incr_order_ids = set(orders_incr["order_id"].astype(str).tolist()) if "order_id" in orders_incr.columns else set()
    if "order_id" not in order_items.columns:
        oi_base, oi_incr = order_items.copy(), order_items.iloc[0:0].copy()
        stats.append(SplitStats("order_items.csv", len(oi_base), len(oi_incr), "fk_split", "order_id_missing_in_order_items"))
    else:
        oid = order_items["order_id"].astype(str)
        oi_incr = order_items[oid.isin(incr_order_ids)].copy()
        oi_base = order_items[~oid.isin(incr_order_ids)].copy()
        stats.append(SplitStats("order_items.csv", len(oi_base), len(oi_incr), "fk_split", "by orders_incr.order_id"))

    # 3) Split purchase_orders by purchase_order_date
    po_base, po_incr, info = _split_by_date_quantile(pos, "purchase_order_date", holdout_pct)
    stats.append(SplitStats("purchase_orders.csv", len(po_base), len(po_incr), "date_quantile", info))

    # 4) Split purchase_order_items by incremental purchase_order_id
    incr_po_ids = set(po_incr["purchase_order_id"].astype(str).tolist()) if "purchase_order_id" in po_incr.columns else set()
    if "purchase_order_id" not in pois.columns:
        poi_base, poi_incr = pois.copy(), pois.iloc[0:0].copy()
        stats.append(SplitStats("purchase_order_items.csv", len(poi_base), len(poi_incr), "fk_split", "purchase_order_id_missing_in_poi"))
    else:
        pid = pois["purchase_order_id"].astype(str)
        poi_incr = pois[pid.isin(incr_po_ids)].copy()
        poi_base = pois[~pid.isin(incr_po_ids)].copy()
        stats.append(SplitStats("purchase_order_items.csv", len(poi_base), len(poi_incr), "fk_split", "by po_incr.purchase_order_id"))

    # Copy all staging CSVs to staging_base first
    all_csvs = sorted(staging_dir.glob("*.csv"))
    if not all_csvs:
        raise FileNotFoundError(f"No staging CSVs found in {staging_dir}")

    for csv_path in all_csvs:
        df = read_csv(csv_path)
        write_csv(df, staging_base / csv_path.name)

        # default: incremental empty for non-transactional tables
        if csv_path.name not in {"orders.csv", "order_items.csv", "purchase_orders.csv", "purchase_order_items.csv"}:
            empty = df.iloc[0:0].copy()
            write_csv(empty, staging_incr / csv_path.name)

    # Overwrite base + incremental for the four transactional tables
    write_csv(orders_base, staging_base / "orders.csv")
    write_csv(orders_incr, staging_incr / "orders.csv")

    write_csv(oi_base, staging_base / "order_items.csv")
    write_csv(oi_incr, staging_incr / "order_items.csv")

    write_csv(po_base, staging_base / "purchase_orders.csv")
    write_csv(po_incr, staging_incr / "purchase_orders.csv")

    write_csv(poi_base, staging_base / "purchase_order_items.csv")
    write_csv(poi_incr, staging_incr / "purchase_order_items.csv")

    # Report
    report = {
        "holdout_pct": holdout_pct,
        "staging_dir": str(staging_dir),
        "staging_base": str(staging_base),
        "staging_incremental": str(staging_incr),
        "tables": [asdict(s) for s in stats],
        "note": "Run pipeline using staging_base copied into staging. Then append staging_incremental into staging for demo.",
    }

    report_path = PATHS.QUALITY_DIR / "demo_split_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("✅ Demo split complete.")
    print(f"Base staging:        {staging_base}")
    print(f"Incremental staging: {staging_incr}")
    print(f"Report:             {report_path}")
    print("Split summary:")
    for s in stats:
        print(f" - {s.table}: base={s.base_rows}, incr={s.incremental_rows} ({s.notes})")


if __name__ == "__main__":
    main()
