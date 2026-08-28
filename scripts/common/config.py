"""
scripts/common/config.py

Central configuration for paths, logging, and constants used across the project.
Keep ALL paths here so every script stays clean and consistent.

Assumptions:
- Project root is the parent of the 'scripts/' folder.
- Cleaned Excel is stored at: data/clean/supply_chain_cleaned.xlsx
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Paths:
    # Project root (../.. from this file: scripts/common/config.py)
    PROJECT_ROOT: Path

    # Source inputs
    CLEAN_EXCEL_PATH: Path

    # Processing outputs
    STAGING_DIR: Path
    DWH_DIR: Path
    DWH_MART_DIR: Path

    # Logs / Reports
    LOG_DIR: Path
    QUALITY_DIR: Path


def _project_root() -> Path:
    # scripts/common/config.py -> scripts/common -> scripts -> project_root
    return Path(__file__).resolve().parents[2]


PATHS = Paths(
    PROJECT_ROOT=_project_root(),
    CLEAN_EXCEL_PATH=_project_root() / "data" / "clean" / "supply_chain_cleaned.xlsx",
    STAGING_DIR=_project_root() / "data" / "staging",
    DWH_DIR=_project_root() / "data" / "dwh",
    DWH_MART_DIR=_project_root() / "data" / "dwh_mart",
    LOG_DIR=_project_root() / "logs",
    QUALITY_DIR=_project_root() / "data" / "quality",
)

# Sheet names expected in the cleaned Excel (helps validation)
EXPECTED_SHEETS = [
    "categories",
    "departments",
    "products",
    "customers",
    "suppliers",
    "warehouses",
    "product_supplier",
    "inventory",
    "orders",
    "order_items",
    "purchase_orders",
    "purchase_order_items",
]

# Date columns we will use to build dim_date
DATE_COLUMNS_BY_TABLE = {
    "orders": ["order_date", "shipping_date"],
    "purchase_orders": ["purchase_order_date", "expected_delivery_date", "actual_delivery_date"],
    "inventory": ["last_restock_date"],
    "product_supplier": ["last_supply_date"],
}

# Default CSV settings
CSV_ENCODING = "utf-8"
CSV_INDEX = False


def env_bool(name: str, default: bool = False) -> bool:
    """Parse environment variable into boolean safely."""
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "t", "yes", "y", "on"}
