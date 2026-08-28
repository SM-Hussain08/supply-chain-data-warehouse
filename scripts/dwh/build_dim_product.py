"""
scripts/dwh/build_dim_product.py

Build dim_product from staging tables:
- products.csv
- categories.csv

Denormalizes category fields into dim_product for simplicity.

Output:
- data/dwh/dim_product.csv

Run:
python -m scripts.dwh.build_dim_product
"""

from __future__ import annotations

import pandas as pd

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv
from scripts.common.utils_quality import (
    CheckResult,
    basic_table_profile,
    check_primary_key_unique,
    check_required_columns,
    check_foreign_key_integrity,
    check_non_negative,
    write_quality_report,
)


REQUIRED_PRODUCTS_COLS = [
    "product_card_id",
    "product_category_id",
    "product_name",
    "product_price",
    "label",
]

REQUIRED_CATEGORIES_COLS = [
    "category_id",
    "category_name",
]


def _safe_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def main() -> None:
    ensure_dir(PATHS.DWH_DIR)

    products_path = PATHS.STAGING_DIR / "products.csv"
    categories_path = PATHS.STAGING_DIR / "categories.csv"

    products = read_csv(products_path)
    categories = read_csv(categories_path)

    checks: list[CheckResult] = []

    # --- Required columns checks ---
    checks.append(check_required_columns(products, REQUIRED_PRODUCTS_COLS, "products_required_columns"))
    checks.append(check_required_columns(categories, REQUIRED_CATEGORIES_COLS, "categories_required_columns"))

    # --- PK uniqueness checks ---
    checks.append(check_primary_key_unique(products, ["product_card_id"], "products_pk_unique", allow_nulls=False))
    checks.append(check_primary_key_unique(categories, ["category_id"], "categories_pk_unique", allow_nulls=False))

    # --- FK integrity: product_category_id must exist in categories.category_id ---
    checks.append(
        check_foreign_key_integrity(
            child_df=products,
            child_col="product_category_id",
            parent_df=categories,
            parent_col="category_id",
            check_name="products_category_fk_integrity",
            allow_nulls=False,
        )
    )

    # --- Basic cleaning / standardization ---
    # list_price as numeric
    products["product_price"] = _safe_float(products["product_price"])

    # Check non-negative price (if negatives exist, it fails and you can decide how to handle)
    checks.append(check_non_negative(products, ["product_price"], "products_price_non_negative"))

    # Trim key fields
    for col in ["product_card_id", "product_category_id", "product_name", "label"]:
        if col in products.columns:
            products[col] = products[col].astype(str).str.strip()

    for col in ["category_id", "category_name"]:
        if col in categories.columns:
            categories[col] = categories[col].astype(str).str.strip()

    # --- Join products -> categories ---
    dim = products.merge(
        categories,
        how="left",
        left_on="product_category_id",
        right_on="category_id",
        suffixes=("", "_cat"),
    )

    # --- Build final dim_product columns ---
    dim_product = pd.DataFrame({
        "product_id": dim["product_card_id"],
        "product_name": dim["product_name"],
        "category_id": dim["product_category_id"],
        "category_name": dim["category_name"],
        "label": dim["label"],
        "list_price": dim["product_price"],
    })

    # Remove completely empty product_id rows (shouldn’t happen if PK check passed)
    dim_product = dim_product.dropna(subset=["product_id"]).copy()

    # Deduplicate just in case (keep first)
    dim_product = dim_product.drop_duplicates(subset=["product_id"], keep="first").reset_index(drop=True)

    # Surrogate key
    dim_product.insert(0, "product_key", range(1, len(dim_product) + 1))

    # Final checks
    checks.append(
        CheckResult(
            name="dim_product_rowcount_gt_0",
            passed=(len(dim_product) > 0),
            details={"rows": int(len(dim_product))},
        )
    )
    checks.append(
        CheckResult(
            name="dim_product_product_id_unique",
            passed=dim_product["product_id"].is_unique,
            details={"unique": bool(dim_product["product_id"].is_unique)},
        )
    )

    out_path = PATHS.DWH_DIR / "dim_product.csv"
    write_csv(dim_product, out_path)

    report_path = write_quality_report(
        report_name="dim_product_report",
        checks=checks,
        profile={
            "products_profile": basic_table_profile(products),
            "categories_profile": basic_table_profile(categories),
            "dim_product_rows": int(len(dim_product)),
        },
    )

    print("✅ dim_product built successfully.")
    print(f"Output: {out_path}")
    print(f"Rows: {len(dim_product)}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
