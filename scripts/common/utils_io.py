"""
scripts/common/utils_io.py

Shared I/O utilities:
- Ensure folders exist
- Standardize column names
- Read Excel sheets
- Export all sheets to staging CSVs
- Write CSVs with consistent settings
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, Optional

import pandas as pd

from scripts.common.config import PATHS, CSV_ENCODING, CSV_INDEX


def ensure_dir(path: Path) -> None:
    """Create directory if it doesn't exist."""
    path.mkdir(parents=True, exist_ok=True)


def standardize_column_name(name: str) -> str:
    """
    Convert column names to a safe, consistent format:
    - strip whitespace
    - lowercase
    - spaces and hyphens -> underscore
    - remove weird characters
    - collapse multiple underscores
    """
    s = str(name).strip().lower()
    s = s.replace(" ", "_").replace("-", "_")
    s = re.sub(r"[^a-z0-9_]", "", s)
    s = re.sub(r"_+", "_", s)
    return s


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df with standardized column names."""
    out = df.copy()
    out.columns = [standardize_column_name(c) for c in out.columns]
    return out


def read_excel_sheet(excel_path: Path, sheet_name: str, *, dtype: Optional[dict] = None) -> pd.DataFrame:
    """
    Read one sheet from Excel safely.
    - Standardizes columns
    - Keeps NaNs as NaNs (no forced fills here)
    """
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    df = pd.read_excel(excel_path, sheet_name=sheet_name, dtype=dtype)
    df = standardize_columns(df)
    return df


def write_csv(df: pd.DataFrame, out_path: Path) -> None:
    """Write dataframe to CSV with consistent defaults."""
    ensure_dir(out_path.parent)
    df.to_csv(out_path, index=CSV_INDEX, encoding=CSV_ENCODING)


def export_all_sheets_to_staging(
    excel_path: Path,
    output_dir: Path,
    *,
    sheet_names: Optional[Iterable[str]] = None,
    nrows: Optional[int] = None
) -> Dict[str, Path]:
    """
    Export all (or selected) Excel sheets into individual staging CSVs.

    Inputs:
    - excel_path: path to cleaned Excel
    - output_dir: typically data/staging/
    - sheet_names: optional subset; if None, exports all sheets
    - nrows: optional limit for quick testing

    Returns: dict of {sheet_name: csv_path}
    """
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    ensure_dir(output_dir)

    xl = pd.ExcelFile(excel_path)
    sheets = list(sheet_names) if sheet_names is not None else xl.sheet_names

    out_map: Dict[str, Path] = {}
    for sheet in sheets:
        df = pd.read_excel(excel_path, sheet_name=sheet, nrows=nrows)
        df = standardize_columns(df)

        # Basic string cleanup (safe + helpful)
        for col in df.select_dtypes(include=["object"]).columns:
            df[col] = df[col].astype(str).str.strip().replace({"nan": None, "None": None})

        out_path = output_dir / f"{sheet}.csv"
        write_csv(df, out_path)
        out_map[sheet] = out_path

    return out_map


def read_csv(path: Path, *, dtype: Optional[dict] = None) -> pd.DataFrame:
    """Read CSV with consistent defaults."""
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")
    df = pd.read_csv(path, dtype=dtype, encoding=CSV_ENCODING)
    df = standardize_columns(df)
    return df


# Quick CLI test (optional)
if __name__ == "__main__":
    # Exports your cleaned Excel into data/staging/*.csv
    exported = export_all_sheets_to_staging(
        excel_path=PATHS.CLEAN_EXCEL_PATH,
        output_dir=PATHS.STAGING_DIR,
    )
    print("Exported staging CSVs:")
    for k, v in exported.items():
        print(f" - {k}: {v}")
