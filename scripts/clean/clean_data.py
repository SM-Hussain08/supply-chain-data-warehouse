#!/usr/bin/env python3
"""
clean_data.py

Intense, auditable cleaning for the Supply Chain dataset.
- Reads multi-sheet Excel from raw path.
- Cleans each table with explicit, documented logic.
- Enforces types, normalizes casing, validates IDs/emails/phones.
- Imputes missing values using median/mode where appropriate.
- Performs cross-table foreign key checks and consistency validations.
- Logs all actions to cleaning_report.log and console.
- Writes cleaned outputs to a separate Excel file for safe DAG integration.

Author: Syed's data warehouse project
"""

import os
import re
import logging
from pathlib import Path

import pandas as pd
import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)

# -----------------------------
# Configuration
# -----------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_EXCEL_PATH = PROJECT_ROOT / "data" / "raw" / "supply_chain_data_dirty.xlsx"
CLEANED_EXCEL_PATH = PROJECT_ROOT / "data" / "clean" / "supply_chain_cleaned.xlsx"
LOG_PATH = PROJECT_ROOT / "logs" / "cleaning_report.log"

CLEANED_EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# -----------------------------
# Logging setup
# -----------------------------
logger = logging.getLogger("supply_chain_cleaning")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(LOG_PATH, mode="w", encoding="utf-8")
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

# -----------------------------
# Helper utilities
# -----------------------------
ID_PATTERNS = {
    "category_id": re.compile(r"^CAT-[A-Z0-9]+$"),
    "department_id": re.compile(r"^DEPT-\d{3}$"),
    "product_card_id": re.compile(r"^PROD-\d{6}$"),
    "customer_id": re.compile(r"^CUST-\d{6}$"),
    "supplier_id": re.compile(r"^SUP-\d{6}$"),
    "warehouse_id": re.compile(r"^WH-\d{3}$"),
    "product_supplier_id": re.compile(r"^PS-\d{6}$"),
    "inventory_id": re.compile(r"^INV-\d{6}$"),
    "order_id": re.compile(r"^ORD-\d{8}$"),
    "order_item_id": re.compile(r"^OI-\d{6}$"),
    "purchase_order_id": re.compile(r"^PO-\d{8}$"),
    "purchase_order_item_id": re.compile(r"^POI-\d{6}$"),
}

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_DIGITS_PATTERN = re.compile(r"\d+")

def to_title(s: pd.Series) -> pd.Series:
    """Standardize to title case for city/state/country-like fields."""
    return s.astype(str).str.strip().str.title()

def to_upper(s: pd.Series) -> pd.Series:
    """Standardize to upper case for codes/regions."""
    return s.astype(str).str.strip().str.upper()

def strip_whitespace(s: pd.Series) -> pd.Series:
    """Trim whitespace without changing case (for product names, etc.)."""
    return s.astype(str).str.strip()

def enforce_regex(series: pd.Series, pattern: re.Pattern, field_name: str) -> pd.Series:
    """Keep values matching regex; set invalid to NaN for later handling."""
    valid_mask = series.astype(str).str.match(pattern)
    invalid_count = (~valid_mask).sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} invalid values flagged as NaN due to regex mismatch.")
    series = series.where(valid_mask, np.nan)
    return series

def coerce_datetime(series: pd.Series, field_name: str) -> pd.Series:
    """Convert to datetime; invalids become NaT."""
    coerced = pd.to_datetime(series, errors="coerce")
    invalid_count = coerced.isna().sum() - series.isna().sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} values could not be parsed as datetime and were set to NaT.")
    return coerced

def coerce_float(series: pd.Series, field_name: str) -> pd.Series:
    """Convert to float; invalids become NaN."""
    coerced = pd.to_numeric(series, errors="coerce")
    invalid_count = coerced.isna().sum() - series.isna().sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} values could not be parsed as float and were set to NaN.")
    return coerced

def coerce_int(series: pd.Series, field_name: str) -> pd.Series:
    """Convert to integer via numeric coercion; invalids become NaN."""
    coerced = pd.to_numeric(series, errors="coerce")
    invalid_count = coerced.isna().sum() - series.isna().sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} values could not be parsed as int and were set to NaN.")
    return coerced

def fill_with_median(series: pd.Series, field_name: str) -> pd.Series:
    """Fill NaN with median for numeric fields."""
    if series.dtype.kind in "biufc":
        median_val = series.median()
        na_count = series.isna().sum()
        if na_count > 0:
            logger.info(f"{field_name}: Filled {na_count} missing values with median={median_val}.")
            series = series.fillna(median_val)
    return series

def fill_with_mode(series: pd.Series, field_name: str) -> pd.Series:
    """Fill NaN with mode for categorical fields."""
    mode_vals = series.mode(dropna=True)
    if len(mode_vals) > 0:
        mode_val = mode_vals.iloc[0]
        na_count = series.isna().sum()
        if na_count > 0:
            logger.info(f"{field_name}: Filled {na_count} missing values with mode='{mode_val}'.")
            series = series.fillna(mode_val)
    else:
        na_count = series.isna().sum()
        if na_count > 0:
            logger.info(f"{field_name}: No mode found; filled {na_count} missing values with 'Unknown'.")
            series = series.fillna("Unknown")
    return series

def fill_dates_with_median(series: pd.Series, field_name: str) -> pd.Series:
    """Fill NaT with median date (more realistic than 1970-01-01)."""
    if not pd.api.types.is_datetime64_any_dtype(series):
        series = coerce_datetime(series, field_name)
    na_count = series.isna().sum()
    if na_count > 0:
        valid = series.dropna()
        if len(valid) > 0:
            median_ts = valid.sort_values().iloc[len(valid)//2]
            logger.info(f"{field_name}: Filled {na_count} missing dates with median date {median_ts.date()}.")
            series = series.fillna(median_ts)
        else:
            today = pd.Timestamp.today().normalize()
            logger.info(f"{field_name}: No valid dates; filled {na_count} missing with today's date {today.date()}.")
            series = series.fillna(today)
    return series

def normalize_zipcode(series: pd.Series, field_name: str) -> pd.Series:
    """Ensure zipcode is a numeric-like string; invalids become '00000'."""
    s = series.astype(str).str.strip()
    s = s.where(s.str.match(r"^\d{4,10}$"), "00000")
    invalid_count = (s == "00000").sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} invalid zipcodes normalized to '00000'.")
    return s

def normalize_email(series: pd.Series, field_name: str) -> pd.Series:
    """Validate email; invalids become 'unknown@example.com'."""
    s = series.astype(str).str.strip()
    valid_mask = s.str.match(EMAIL_PATTERN)
    invalid_count = (~valid_mask).sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} invalid emails replaced with 'unknown@example.com'.")
    s = s.where(valid_mask, "unknown@example.com")
    return s

def normalize_phone(series: pd.Series, field_name: str) -> pd.Series:
    """Normalize phone to digits-only; invalids become '0000000000'."""
    s = series.astype(str).str.strip()
    digits = s.str.findall(PHONE_DIGITS_PATTERN).str.join("")
    digits = digits.where(digits.str.len() >= 7, "0000000000")
    invalid_count = (digits == "0000000000").sum()
    if invalid_count > 0:
        logger.info(f"{field_name}: {invalid_count} invalid phones normalized to '0000000000'.")
    return digits

def drop_rows_missing_critical(df: pd.DataFrame, critical_cols: list, table_name: str) -> pd.DataFrame:
    """Drop rows where any critical ID is missing."""
    before = len(df)
    df = df.dropna(subset=critical_cols)
    after = len(df)
    dropped = before - after
    if dropped > 0:
        logger.info(f"{table_name}: Dropped {dropped} rows due to missing critical columns {critical_cols}.")
    return df

def fk_filter(df: pd.DataFrame, fk_col: str, valid_set: set, table_name: str) -> pd.DataFrame:
    """Filter rows where foreign key exists in valid_set; log dropped count."""
    before = len(df)
    df = df[df[fk_col].isin(valid_set)]
    after = len(df)
    dropped = before - after
    if dropped > 0:
        logger.info(f"{table_name}: Dropped {dropped} rows due to invalid foreign key '{fk_col}'.")
    return df

# -----------------------------
# Cleaning functions per table
# -----------------------------
def clean_categories(df: pd.DataFrame) -> pd.DataFrame:
    """
    categories:
    - category_id: enforce regex ^CAT-[A-Z0-9]+$, drop rows with missing/invalid.
    - category_name: title case; fill missing with 'Unknown'.
    """
    df["category_id"] = enforce_regex(df["category_id"], ID_PATTERNS["category_id"], "categories.category_id")
    df["category_name"] = to_title(df["category_name"])
    df["category_name"] = df["category_name"].replace("", np.nan)
    df["category_name"] = df["category_name"].fillna("Unknown")

    df = drop_rows_missing_critical(df, ["category_id"], "categories")
    return df

def clean_departments(df: pd.DataFrame) -> pd.DataFrame:
    """
    departments:
    - department_id: enforce ^DEPT-\\d{3}$; drop invalid/missing.
    - department_name: title case; fill missing with 'Unknown'.
    """
    df["department_id"] = enforce_regex(df["department_id"], ID_PATTERNS["department_id"], "departments.department_id")
    df["department_name"] = to_title(df["department_name"]).replace("", np.nan).fillna("Unknown")
    df = drop_rows_missing_critical(df, ["department_id"], "departments")
    return df

def clean_products(df: pd.DataFrame, categories_df: pd.DataFrame) -> pd.DataFrame:
    """
    products:
    - product_card_id: enforce ^PROD-\\d{6}$; drop invalid/missing.
    - product_category_id: must exist in categories.category_id; invalid rows dropped.
    - product_name: trim whitespace only (retain original casing).
    - product_price: float; fill missing with median; drop negatives.
    - label: normalize to title case; fill missing with 'Standard'.
    """
    df["product_card_id"] = enforce_regex(df["product_card_id"], ID_PATTERNS["product_card_id"], "products.product_card_id")
    df = drop_rows_missing_critical(df, ["product_card_id"], "products")

    valid_categories = set(categories_df["category_id"])
    df["product_category_id"] = df["product_category_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "product_category_id", valid_categories, "products")

    df["product_name"] = strip_whitespace(df["product_name"])
    df["product_price"] = coerce_float(df["product_price"], "products.product_price")
    neg_count = (df["product_price"] < 0).sum()
    if neg_count > 0:
        logger.info(f"products.product_price: {neg_count} negative prices set to NaN.")
        df.loc[df["product_price"] < 0, "product_price"] = np.nan
    df["product_price"] = fill_with_median(df["product_price"], "products.product_price")

    df["label"] = to_title(df["label"]).replace("", np.nan).fillna("Standard")
    return df

def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    """
    customers:
    - customer_id: enforce ^CUST-\\d{6}$; drop invalid/missing.
    - customer_segment: title case; fill missing with 'Unknown'.
    - city/state/country: title case; fill missing with 'Unknown'.
    - zipcode: normalize numeric-like string; invalid -> '00000'.
    - latitude/longitude: float; invalid -> NaN (no imputation).
    - market: upper case; fill missing with 'UNKNOWN'.
    """
    df["customer_id"] = enforce_regex(df["customer_id"], ID_PATTERNS["customer_id"], "customers.customer_id")
    df = drop_rows_missing_critical(df, ["customer_id"], "customers")

    df["customer_segment"] = to_title(df["customer_segment"]).replace("", np.nan).fillna("Unknown")
    df["customer_city"] = to_title(df["customer_city"]).replace("", np.nan).fillna("Unknown")
    df["customer_state"] = to_title(df["customer_state"]).replace("", np.nan).fillna("Unknown")
    df["customer_country"] = to_title(df["customer_country"]).replace("", np.nan).fillna("Unknown")

    df["customer_zipcode"] = normalize_zipcode(df["customer_zipcode"], "customers.customer_zipcode")

    df["latitude"] = coerce_float(df["latitude"], "customers.latitude")
    df["longitude"] = coerce_float(df["longitude"], "customers.longitude")

    df["market"] = to_upper(df["market"]).replace("", np.nan).fillna("UNKNOWN")
    return df

def clean_suppliers(df: pd.DataFrame) -> pd.DataFrame:
    """
    suppliers:
    - supplier_id: enforce ^SUP-\\d{6}$; drop invalid/missing.
    - supplier_name/contact_person: title case.
    - supplier_email: validate; invalid -> 'unknown@example.com'.
    - supplier_phone: digits-only; invalid -> '0000000000'.
    - address/city/state/country: title case; fill missing with 'Unknown'.
    - zipcode: normalize numeric-like string; invalid -> '00000'.
    - supplier_rating: float; fill missing with mean; clamp to [0,5].
    - payment_terms: normalize to title case; fill missing with 'Unknown'.
    """
    df["supplier_id"] = enforce_regex(df["supplier_id"], ID_PATTERNS["supplier_id"], "suppliers.supplier_id")
    df = drop_rows_missing_critical(df, ["supplier_id"], "suppliers")

    df["supplier_name"] = to_title(df["supplier_name"])
    df["supplier_contact_person"] = to_title(df["supplier_contact_person"])
    df["supplier_email"] = normalize_email(df["supplier_email"], "suppliers.supplier_email")
    df["supplier_phone"] = normalize_phone(df["supplier_phone"], "suppliers.supplier_phone")

    df["supplier_address"] = to_title(df["supplier_address"]).replace("", np.nan).fillna("Unknown")
    df["supplier_city"] = to_title(df["supplier_city"]).replace("", np.nan).fillna("Unknown")
    df["supplier_state"] = to_title(df["supplier_state"]).replace("", np.nan).fillna("Unknown")
    df["supplier_country"] = to_title(df["supplier_country"]).replace("", np.nan).fillna("Unknown")
    df["supplier_zipcode"] = normalize_zipcode(df["supplier_zipcode"], "suppliers.supplier_zipcode")

    df["supplier_rating"] = coerce_float(df["supplier_rating"], "suppliers.supplier_rating")
    df["supplier_rating"] = df["supplier_rating"].clip(lower=0, upper=5)
    mean_rating = df["supplier_rating"].mean()
    na_count = df["supplier_rating"].isna().sum()
    if na_count > 0:
        logger.info(f"suppliers.supplier_rating: Filled {na_count} missing with mean={mean_rating}.")
        df["supplier_rating"] = df["supplier_rating"].fillna(mean_rating)

    df["payment_terms"] = to_title(df["payment_terms"]).replace("", np.nan).fillna("Unknown")
    return df

def clean_warehouses(df: pd.DataFrame) -> pd.DataFrame:
    """
    warehouses:
    - warehouse_id: enforce ^WH-\\d{3}$; drop invalid/missing.
    - name/address/city/state/country: title case; fill missing with 'Unknown'.
    - zipcode: normalize numeric-like string; invalid -> '00000'.
    - capacity: int; fill missing with median; negatives -> NaN then median.
    - manager: title case; fill missing with 'Unknown'.
    """
    df["warehouse_id"] = enforce_regex(df["warehouse_id"], ID_PATTERNS["warehouse_id"], "warehouses.warehouse_id")
    df = drop_rows_missing_critical(df, ["warehouse_id"], "warehouses")

    df["warehouse_name"] = to_title(df["warehouse_name"]).replace("", np.nan).fillna("Unknown")
    df["warehouse_address"] = to_title(df["warehouse_address"]).replace("", np.nan).fillna("Unknown")
    df["warehouse_city"] = to_title(df["warehouse_city"]).replace("", np.nan).fillna("Unknown")
    df["warehouse_state"] = to_title(df["warehouse_state"]).replace("", np.nan).fillna("Unknown")
    df["warehouse_country"] = to_title(df["warehouse_country"]).replace("", np.nan).fillna("Unknown")
    df["warehouse_zipcode"] = normalize_zipcode(df["warehouse_zipcode"], "warehouses.warehouse_zipcode")

    df["warehouse_capacity"] = coerce_int(df["warehouse_capacity"], "warehouses.warehouse_capacity")
    neg_count = (df["warehouse_capacity"] < 0).sum()
    if neg_count > 0:
        logger.info(f"warehouses.warehouse_capacity: {neg_count} negative capacities set to NaN.")
        df.loc[df["warehouse_capacity"] < 0, "warehouse_capacity"] = np.nan
    df["warehouse_capacity"] = fill_with_median(df["warehouse_capacity"], "warehouses.warehouse_capacity")

    df["warehouse_manager"] = to_title(df["warehouse_manager"]).replace("", np.nan).fillna("Unknown")
    return df

def clean_product_supplier(df: pd.DataFrame, products_df: pd.DataFrame, suppliers_df: pd.DataFrame) -> pd.DataFrame:
    """
    product_supplier:
    - product_supplier_id: enforce ^PS-\\d{6}$; drop invalid/missing.
    - product_id: FK to products.product_card_id; invalid rows dropped.
    - supplier_id: FK to suppliers.supplier_id; invalid rows dropped.
    - supply_price: float; fill missing with median; negatives -> NaN then median.
    - lead_time_days: int; fill missing with median; negatives -> NaN then median.
    - minimum_order_quantity: int; fill missing with median; negatives -> NaN then median.
    - is_primary_supplier: boolean-like; normalize to True/False; missing -> False.
    - last_supply_date: datetime; fill missing with median date.
    """
    df["product_supplier_id"] = enforce_regex(df["product_supplier_id"], ID_PATTERNS["product_supplier_id"], "product_supplier.product_supplier_id")
    df = drop_rows_missing_critical(df, ["product_supplier_id"], "product_supplier")

    valid_products = set(products_df["product_card_id"])
    valid_suppliers = set(suppliers_df["supplier_id"])
    df["product_id"] = df["product_id"].astype(str).str.strip().str.upper()
    df["supplier_id"] = df["supplier_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "product_id", valid_products, "product_supplier")
    df = fk_filter(df, "supplier_id", valid_suppliers, "product_supplier")

    df["supply_price"] = coerce_float(df["supply_price"], "product_supplier.supply_price")
    df.loc[df["supply_price"] < 0, "supply_price"] = np.nan
    df["supply_price"] = fill_with_median(df["supply_price"], "product_supplier.supply_price")

    df["lead_time_days"] = coerce_int(df["lead_time_days"], "product_supplier.lead_time_days")
    df.loc[df["lead_time_days"] < 0, "lead_time_days"] = np.nan
    df["lead_time_days"] = fill_with_median(df["lead_time_days"], "product_supplier.lead_time_days")

    df["minimum_order_quantity"] = coerce_int(df["minimum_order_quantity"], "product_supplier.minimum_order_quantity")
    df.loc[df["minimum_order_quantity"] < 0, "minimum_order_quantity"] = np.nan
    df["minimum_order_quantity"] = fill_with_median(df["minimum_order_quantity"], "product_supplier.minimum_order_quantity")

    # Normalize boolean-like values
    df["is_primary_supplier"] = df["is_primary_supplier"].astype(str).str.strip().str.lower()
    df["is_primary_supplier"] = df["is_primary_supplier"].map(
        {"true": True, "false": False, "1": True, "0": False}
    ).fillna(False)

    df["last_supply_date"] = coerce_datetime(df["last_supply_date"], "product_supplier.last_supply_date")
    df["last_supply_date"] = fill_dates_with_median(df["last_supply_date"], "product_supplier.last_supply_date")
    return df

def clean_inventory(df: pd.DataFrame, products_df: pd.DataFrame, warehouses_df: pd.DataFrame) -> pd.DataFrame:
    """
    inventory:
    - inventory_id: enforce ^INV-\\d{6}$; drop invalid/missing.
    - product_id: FK to products.product_card_id; invalid rows dropped.
    - warehouse_id: FK to warehouses.warehouse_id; invalid rows dropped.
    - quantity_on_hand/reorder_point/reorder_quantity: int; negatives -> NaN; fill missing with 0.
    - last_restock_date: datetime; fill missing with median date.
    """
    df["inventory_id"] = enforce_regex(df["inventory_id"], ID_PATTERNS["inventory_id"], "inventory.inventory_id")
    df = drop_rows_missing_critical(df, ["inventory_id"], "inventory")

    valid_products = set(products_df["product_card_id"])
    valid_warehouses = set(warehouses_df["warehouse_id"])
    df["product_id"] = df["product_id"].astype(str).str.strip().str.upper()
    df["warehouse_id"] = df["warehouse_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "product_id", valid_products, "inventory")
    df = fk_filter(df, "warehouse_id", valid_warehouses, "inventory")

    for col in ["quantity_on_hand", "reorder_point", "reorder_quantity"]:
        df[col] = coerce_int(df[col], f"inventory.{col}")
        df.loc[df[col] < 0, col] = np.nan
        na_count = df[col].isna().sum()
        if na_count > 0:
            logger.info(f"inventory.{col}: Filled {na_count} missing/invalid with 0.")
            df[col] = df[col].fillna(0)

    df["last_restock_date"] = coerce_datetime(df["last_restock_date"], "inventory.last_restock_date")
    df["last_restock_date"] = fill_dates_with_median(df["last_restock_date"], "inventory.last_restock_date")
    return df

def clean_orders(df: pd.DataFrame, customers_df: pd.DataFrame) -> pd.DataFrame:
    """
    orders:
    - order_id: enforce ^ORD-\\d{8}$; drop invalid/missing.
    - order_customer_id: FK to customers.customer_id; invalid rows dropped.
    - order_date/shipping_date: datetime; fill missing with median date; ensure shipping_date >= order_date (swap if needed).
    - shipping_mode: title case; fill missing with 'Standard'.
    - order_status: title case; fill missing with 'Unknown'.
    - city/state/country: title case; fill missing with 'Unknown'.
    - order_region: upper case; fill missing with 'UNKNOWN'.
    - order_profit_per_order: float; negatives -> NaN; fill missing with 0.
    - payment_type: title case; fill missing with 'Unknown'.
    - order_id: enforce uniqueness; duplicate business keys are logged and the first
      occurrence is retained because the source does not contain enough information
      to reconstruct the corrupted IDs deterministically.
    """
    df["order_id"] = enforce_regex(df["order_id"], ID_PATTERNS["order_id"], "orders.order_id")
    df = drop_rows_missing_critical(df, ["order_id"], "orders")

    valid_customers = set(customers_df["customer_id"])
    df["order_customer_id"] = df["order_customer_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "order_customer_id", valid_customers, "orders")

    duplicate_count = int(df["order_id"].duplicated(keep="first").sum())
    if duplicate_count > 0:
        logger.warning(
            "orders: Removed %d duplicate order_id rows; kept the first occurrence "
            "because the corrupted source does not provide enough information to "
            "reconstruct the original IDs.",
            duplicate_count,
        )
        df = df.drop_duplicates(subset=["order_id"], keep="first").copy()

    df["order_date"] = coerce_datetime(df["order_date"], "orders.order_date")
    df["shipping_date"] = coerce_datetime(df["shipping_date"], "orders.shipping_date")
    df["order_date"] = fill_dates_with_median(df["order_date"], "orders.order_date")
    df["shipping_date"] = fill_dates_with_median(df["shipping_date"], "orders.shipping_date")

    # Ensure shipping_date >= order_date
    invalid_seq = (df["shipping_date"] < df["order_date"]).sum()
    if invalid_seq > 0:
        logger.info(f"orders: {invalid_seq} rows had shipping_date < order_date; swapped dates for consistency.")
        swap_mask = df["shipping_date"] < df["order_date"]
        tmp = df.loc[swap_mask, "order_date"].copy()
        df.loc[swap_mask, "order_date"] = df.loc[swap_mask, "shipping_date"]
        df.loc[swap_mask, "shipping_date"] = tmp

    df["shipping_mode"] = to_title(df["shipping_mode"]).replace("", np.nan).fillna("Standard")
    df["order_status"] = to_title(df["order_status"]).replace("", np.nan).fillna("Unknown")
    df["order_city"] = to_title(df["order_city"]).replace("", np.nan).fillna("Unknown")
    df["order_state"] = to_title(df["order_state"]).replace("", np.nan).fillna("Unknown")
    df["order_country"] = to_title(df["order_country"]).replace("", np.nan).fillna("Unknown")
    df["order_region"] = to_upper(df["order_region"]).replace("", np.nan).fillna("UNKNOWN")

    df["order_profit_per_order"] = coerce_float(df["order_profit_per_order"], "orders.order_profit_per_order")
    df.loc[df["order_profit_per_order"] < 0, "order_profit_per_order"] = np.nan
    na_count = df["order_profit_per_order"].isna().sum()
    if na_count > 0:
        logger.info(f"orders.order_profit_per_order: Filled {na_count} missing/invalid with 0.")
        df["order_profit_per_order"] = df["order_profit_per_order"].fillna(0)

    df["payment_type"] = to_title(df["payment_type"]).replace("", np.nan).fillna("Unknown")
    return df

def clean_order_items(df: pd.DataFrame, orders_df: pd.DataFrame, products_df: pd.DataFrame) -> pd.DataFrame:
    """
    order_items:
    - order_item_id: enforce ^OI-\\d{6}$; drop invalid/missing.
    - order_id: FK to orders.order_id; invalid rows dropped.
    - order_item_cardprod_id: FK to products.product_card_id; invalid rows dropped.
    - order_item_quantity: int; negatives -> NaN; fill missing with 0.
    - order_item_product_price/discount/discount_rate/total_amount/profit_ratio/sales: float; negatives -> NaN; fill missing with 0.
    - Consistency: sales == total_amount (if mismatch, set sales = total_amount and log count).
    """
    df["order_item_id"] = enforce_regex(df["order_item_id"], ID_PATTERNS["order_item_id"], "order_items.order_item_id")
    df = drop_rows_missing_critical(df, ["order_item_id"], "order_items")

    valid_orders = set(orders_df["order_id"])
    valid_products = set(products_df["product_card_id"])
    df["order_id"] = df["order_id"].astype(str).str.strip().str.upper()
    df["order_item_cardprod_id"] = df["order_item_cardprod_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "order_id", valid_orders, "order_items")
    df = fk_filter(df, "order_item_cardprod_id", valid_products, "order_items")

    df["order_item_quantity"] = coerce_int(df["order_item_quantity"], "order_items.order_item_quantity")
    df.loc[df["order_item_quantity"] < 0, "order_item_quantity"] = np.nan
    df["order_item_quantity"] = df["order_item_quantity"].fillna(0)

    for col in [
        "order_item_product_price",
        "order_item_discount",
        "order_item_discount_rate",
        "order_item_total_amount",
        "order_item_profit_ratio",
        "sales",
    ]:
        df[col] = coerce_float(df[col], f"order_items.{col}")
        df.loc[df[col] < 0, col] = np.nan
        na_count = df[col].isna().sum()
        if na_count > 0:
            logger.info(f"order_items.{col}: Filled {na_count} missing/invalid with 0.")
            df[col] = df[col].fillna(0)

    mismatch = (df["sales"].round(2) != df["order_item_total_amount"].round(2)).sum()
    if mismatch > 0:
        logger.info(f"order_items: {mismatch} rows had sales != total_amount; set sales = total_amount.")
        df["sales"] = df["order_item_total_amount"]
    return df

def clean_purchase_orders(df: pd.DataFrame, suppliers_df: pd.DataFrame) -> pd.DataFrame:
    """
    purchase_orders:
    - purchase_order_id: enforce ^PO-\\d{8}$; drop invalid/missing.
    - supplier_id: FK to suppliers.supplier_id; invalid rows dropped.
    - purchase_order_date/expected_delivery_date/actual_delivery_date: datetime; fill missing with median date.
    - purchase_order_status: title case; fill missing with 'Unknown'.
    - total_amount: float; negatives -> NaN; fill missing with 0.
    - payment_status: title case; fill missing with 'Unknown'.
    """
    df["purchase_order_id"] = enforce_regex(df["purchase_order_id"], ID_PATTERNS["purchase_order_id"], "purchase_orders.purchase_order_id")
    df = drop_rows_missing_critical(df, ["purchase_order_id"], "purchase_orders")

    valid_suppliers = set(suppliers_df["supplier_id"])
    df["supplier_id"] = df["supplier_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "supplier_id", valid_suppliers, "purchase_orders")

    for col in ["purchase_order_date", "expected_delivery_date", "actual_delivery_date"]:
        df[col] = coerce_datetime(df[col], f"purchase_orders.{col}")
        df[col] = fill_dates_with_median(df[col], f"purchase_orders.{col}")

    df["purchase_order_status"] = to_title(df["purchase_order_status"]).replace("", np.nan).fillna("Unknown")

    df["total_amount"] = coerce_float(df["total_amount"], "purchase_orders.total_amount")
    df.loc[df["total_amount"] < 0, "total_amount"] = np.nan
    na_count = df["total_amount"].isna().sum()
    if na_count > 0:
        logger.info(f"purchase_orders.total_amount: Filled {na_count} missing/invalid with 0.")
        df["total_amount"] = df["total_amount"].fillna(0)

    df["payment_status"] = to_title(df["payment_status"]).replace("", np.nan).fillna("Unknown")
    return df

def clean_purchase_order_items(df: pd.DataFrame, purchase_orders_df: pd.DataFrame, products_df: pd.DataFrame) -> pd.DataFrame:
    """
    purchase_order_items:
    - purchase_order_item_id: enforce ^POI-\\d{6}$; drop invalid/missing.
    - purchase_order_id: FK to purchase_orders.purchase_order_id; invalid rows dropped.
    - product_id: FK to products.product_card_id; invalid rows dropped.
    - quantity_ordered/quantity_received: int; negatives -> NaN; fill missing with 0.
    - unit_cost/total_cost: float; negatives -> NaN; fill missing with 0.
    - Consistency: total_cost = quantity_received * unit_cost (recompute and log count).
    """
    df["purchase_order_item_id"] = enforce_regex(df["purchase_order_item_id"], ID_PATTERNS["purchase_order_item_id"], "purchase_order_items.purchase_order_item_id")
    df = drop_rows_missing_critical(df, ["purchase_order_item_id"], "purchase_order_items")

    valid_pos = set(purchase_orders_df["purchase_order_id"])
    valid_products = set(products_df["product_card_id"])
    df["purchase_order_id"] = df["purchase_order_id"].astype(str).str.strip().str.upper()
    df["product_id"] = df["product_id"].astype(str).str.strip().str.upper()
    df = fk_filter(df, "purchase_order_id", valid_pos, "purchase_order_items")
    df = fk_filter(df, "product_id", valid_products, "purchase_order_items")

    for col in ["quantity_ordered", "quantity_received"]:
        df[col] = coerce_int(df[col], f"purchase_order_items.{col}")
        df.loc[df[col] < 0, col] = np.nan
        na_count = df[col].isna().sum()
        if na_count > 0:
            logger.info(f"purchase_order_items.{col}: Filled {na_count} missing/invalid with 0.")
            df[col] = df[col].fillna(0)

    for col in ["unit_cost", "total_cost"]:
        df[col] = coerce_float(df[col], f"purchase_order_items.{col}")
        df.loc[df[col] < 0, col] = np.nan
        na_count = df[col].isna().sum()
        if na_count > 0:
            logger.info(f"purchase_order_items.{col}: Filled {na_count} missing/invalid with 0.")
            df[col] = df[col].fillna(0)

    # Recompute total_cost for consistency
    recompute_mask = (df["total_cost"].round(2) != (df["quantity_received"] * df["unit_cost"]).round(2))
    mismatch = recompute_mask.sum()
    if mismatch > 0:
        logger.info(f"purchase_order_items: {mismatch} rows had inconsistent total_cost; recomputed as quantity_received * unit_cost.")
        df.loc[recompute_mask, "total_cost"] = (df.loc[recompute_mask, "quantity_received"] * df.loc[recompute_mask, "unit_cost"]).round(2)
    return df

# -----------------------------
# Orchestration
# -----------------------------
def read_raw_workbook(path: str) -> dict:
    """Read all sheets from the raw Excel workbook into a dict of DataFrames."""
    logger.info(f"Reading raw workbook: {path}")
    xls = pd.ExcelFile(path)
    sheets = {
        "categories": pd.read_excel(xls, "categories"),
        "departments": pd.read_excel(xls, "departments"),
        "products": pd.read_excel(xls, "products"),
        "customers": pd.read_excel(xls, "customers"),
        "suppliers": pd.read_excel(xls, "suppliers"),
        "warehouses": pd.read_excel(xls, "warehouses"),
        "product_supplier": pd.read_excel(xls, "product_supplier"),
        "inventory": pd.read_excel(xls, "inventory"),
        "orders": pd.read_excel(xls, "orders"),
        "order_items": pd.read_excel(xls, "order_items"),
        "purchase_orders": pd.read_excel(xls, "purchase_orders"),
        "purchase_order_items": pd.read_excel(xls, "purchase_order_items"),
    }
    for name, df in sheets.items():
        logger.info(f"Loaded sheet '{name}' with {len(df)} rows and {len(df.columns)} columns.")
    return sheets

def write_cleaned_workbook(cleaned: dict, path: str):
    """Write cleaned DataFrames to a single Excel workbook."""
    logger.info(f"Writing cleaned workbook: {path}")
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        for name, df in cleaned.items():
            df.to_excel(writer, sheet_name=name, index=False)
            logger.info(f"Wrote sheet '{name}' with {len(df)} rows.")
    logger.info("Finished writing cleaned workbook.")

def main():
    # Read raw
    sheets = read_raw_workbook(RAW_EXCEL_PATH)

    # Clean dimension tables first (for FK validation)
    categories = clean_categories(sheets["categories"])
    departments = clean_departments(sheets["departments"])
    products = clean_products(sheets["products"], categories)
    customers = clean_customers(sheets["customers"])
    suppliers = clean_suppliers(sheets["suppliers"])
    warehouses = clean_warehouses(sheets["warehouses"])

    # Clean fact/bridge tables with FK checks
    product_supplier = clean_product_supplier(sheets["product_supplier"], products, suppliers)
    inventory = clean_inventory(sheets["inventory"], products, warehouses)
    orders = clean_orders(sheets["orders"], customers)
    order_items = clean_order_items(sheets["order_items"], orders, products)
    purchase_orders = clean_purchase_orders(sheets["purchase_orders"], suppliers)
    purchase_order_items = clean_purchase_order_items(sheets["purchase_order_items"], purchase_orders, products)

    cleaned = {
        "categories": categories,
        "departments": departments,
        "products": products,
        "customers": customers,
        "suppliers": suppliers,
        "warehouses": warehouses,
        "product_supplier": product_supplier,
        "inventory": inventory,
        "orders": orders,
        "order_items": order_items,
        "purchase_orders": purchase_orders,
        "purchase_order_items": purchase_order_items,
    }

    # Write cleaned outputs to a separate workbook (safe for DAGs)
    write_cleaned_workbook(cleaned, CLEANED_EXCEL_PATH)

    logger.info("Data cleaning completed successfully. Output: %s", CLEANED_EXCEL_PATH)

if __name__ == "__main__":
    main()
