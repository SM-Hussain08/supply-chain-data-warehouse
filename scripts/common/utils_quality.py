"""
scripts/common/utils_quality.py

Reusable data quality checks for staging / DWH outputs.
Produces:
- simple pass/fail checks
- metrics (row counts, null counts)
- optional JSON report for documentation

Designed to be lightweight and easy to use in scripts and Airflow tasks later.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

from scripts.common.config import PATHS


@dataclass
class CheckResult:
    name: str
    passed: bool
    details: Dict


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def basic_table_profile(df: pd.DataFrame) -> Dict:
    """Return quick profiling metrics for a DataFrame."""
    return {
        "rows": int(len(df)),
        "cols": int(df.shape[1]),
        "nulls_by_col": {c: int(df[c].isna().sum()) for c in df.columns},
        "dtypes": {c: str(df[c].dtype) for c in df.columns},
    }


def check_required_columns(df: pd.DataFrame, required: Sequence[str], check_name: str) -> CheckResult:
    missing = [c for c in required if c not in df.columns]
    passed = len(missing) == 0
    return CheckResult(
        name=check_name,
        passed=passed,
        details={"missing_columns": missing, "required_columns": list(required)},
    )


def check_primary_key_unique(
    df: pd.DataFrame,
    pk_cols: Sequence[str],
    check_name: str,
    allow_nulls: bool = False,
) -> CheckResult:
    """
    Check PK uniqueness and (optionally) nulls.
    For composite PKs, pass multiple columns.
    """
    missing = [c for c in pk_cols if c not in df.columns]
    if missing:
        return CheckResult(
            name=check_name,
            passed=False,
            details={"error": "missing_pk_columns", "missing": missing, "pk_cols": list(pk_cols)},
        )

    pk_df = df[list(pk_cols)].copy()

    null_rows = int(pk_df.isna().any(axis=1).sum())
    if (not allow_nulls) and null_rows > 0:
        return CheckResult(
            name=check_name,
            passed=False,
            details={"error": "nulls_in_pk", "null_rows": null_rows, "pk_cols": list(pk_cols)},
        )

    dup_rows = int(pk_df.duplicated(keep=False).sum())
    passed = dup_rows == 0
    return CheckResult(
        name=check_name,
        passed=passed,
        details={"duplicate_rows": dup_rows, "pk_cols": list(pk_cols)},
    )


def check_foreign_key_integrity(
    child_df: pd.DataFrame,
    child_col: str,
    parent_df: pd.DataFrame,
    parent_col: str,
    check_name: str,
    allow_nulls: bool = True,
) -> CheckResult:
    """
    Ensure every non-null child key exists in parent.
    Returns a small sample of missing keys for debugging.
    """
    if child_col not in child_df.columns:
        return CheckResult(name=check_name, passed=False, details={"error": "missing_child_col", "child_col": child_col})
    if parent_col not in parent_df.columns:
        return CheckResult(name=check_name, passed=False, details={"error": "missing_parent_col", "parent_col": parent_col})

    child_series = child_df[child_col]
    if allow_nulls:
        child_series = child_series.dropna()

    parent_keys = set(parent_df[parent_col].dropna().unique().tolist())
    missing_mask = ~child_series.isin(parent_keys)
    missing_count = int(missing_mask.sum())

    sample_missing = child_series[missing_mask].astype(str).dropna().unique().tolist()[:10]

    return CheckResult(
        name=check_name,
        passed=(missing_count == 0),
        details={
            "child_col": child_col,
            "parent_col": parent_col,
            "missing_count": missing_count,
            "sample_missing": sample_missing,
        },
    )


def check_non_negative(df: pd.DataFrame, cols: Sequence[str], check_name: str) -> CheckResult:
    """Ensure numeric columns are not negative (ignores nulls)."""
    missing_cols = [c for c in cols if c not in df.columns]
    if missing_cols:
        return CheckResult(name=check_name, passed=False, details={"error": "missing_cols", "missing": missing_cols})

    neg_counts = {}
    total_neg = 0
    for c in cols:
        s = pd.to_numeric(df[c], errors="coerce")
        neg = int((s.dropna() < 0).sum())
        neg_counts[c] = neg
        total_neg += neg

    return CheckResult(
        name=check_name,
        passed=(total_neg == 0),
        details={"negative_counts": neg_counts, "total_negative": total_neg},
    )


def write_quality_report(
    report_name: str,
    checks: List[CheckResult],
    profile: Optional[Dict] = None,
    out_dir: Path = PATHS.QUALITY_DIR,
) -> Path:
    """
    Write a JSON report containing checks + optional profile.
    """
    ensure_dir(out_dir)
    payload = {
        "report_name": report_name,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "summary": {
            "total_checks": len(checks),
            "passed": sum(1 for c in checks if c.passed),
            "failed": sum(1 for c in checks if not c.passed),
        },
        "checks": [asdict(c) for c in checks],
        "profile": profile or {},
    }

    out_path = out_dir / f"{report_name}.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path
