"""
scripts/staging/export_clean_excel_to_staging_csv.py

Reads the cleaned Excel workbook (data/clean/supply_chain_cleaned.xlsx),
standardizes headers, performs light validation, and exports each sheet to
data/staging/<sheet>.csv.

This is the first "real" pipeline step and will later become an Airflow task.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from scripts.common.config import PATHS, EXPECTED_SHEETS
from scripts.common.utils_io import export_all_sheets_to_staging
from scripts.common.utils_quality import (
    CheckResult,
    basic_table_profile,
    check_required_columns,
    write_quality_report,
)


def validate_excel_sheets(excel_path: Path) -> list[CheckResult]:
    """
    Validate that expected sheets exist and that each sheet has at least 1 column.
    (Light validation only — heavy checks will happen at dim/fact build time.)
    """
    xl = pd.ExcelFile(excel_path)
    found = set(xl.sheet_names)

    missing = [s for s in EXPECTED_SHEETS if s not in found]
    checks: list[CheckResult] = []

    checks.append(
        CheckResult(
            name="expected_sheets_present",
            passed=(len(missing) == 0),
            details={"missing_sheets": missing, "found_sheets": sorted(list(found))},
        )
    )

    # Check each expected sheet has columns
    for sheet in [s for s in EXPECTED_SHEETS if s in found]:
        df_head = pd.read_excel(excel_path, sheet_name=sheet, nrows=1)
        passed = df_head.shape[1] > 0
        checks.append(
            CheckResult(
                name=f"{sheet}_has_columns",
                passed=passed,
                details={"num_columns": int(df_head.shape[1])},
            )
        )

    return checks


def main() -> None:
    excel_path = PATHS.CLEAN_EXCEL_PATH
    staging_dir = PATHS.STAGING_DIR

    if not excel_path.exists():
        raise FileNotFoundError(f"Cleaned Excel not found: {excel_path}")

    # 1) Validate workbook (light)
    checks = validate_excel_sheets(excel_path)

    # 2) Export staging CSVs
    exported = export_all_sheets_to_staging(
        excel_path=excel_path,
        output_dir=staging_dir,
        sheet_names=EXPECTED_SHEETS,
    )

    # 3) Write a quality report for this step
    #    (profile only for one sample sheet to keep report small)
    sample_sheet = "products" if "products" in exported else next(iter(exported.keys()))
    sample_df = pd.read_csv(exported[sample_sheet])
    profile = basic_table_profile(sample_df)

    report_path = write_quality_report(
        report_name="staging_export_report",
        checks=checks,
        profile={"sample_sheet": sample_sheet, "sample_profile": profile},
    )

    print("✅ Staging export complete.")
    print(f"Clean Excel:  {excel_path}")
    print(f"Staging dir:  {staging_dir}")
    print(f"Quality report: {report_path}")
    print("Exported files:")
    for sheet, path in exported.items():
        print(f" - {sheet}: {path}")


if __name__ == "__main__":
    main()
