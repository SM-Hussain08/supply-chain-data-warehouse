import pandas as pd

from scripts.common.utils_quality import (
    check_foreign_key_integrity,
    check_primary_key_unique,
)


def test_primary_key_check_passes_for_unique_keys():
    df = pd.DataFrame({"id": [1, 2, 3]})
    result = check_primary_key_unique(df, ["id"], "id_pk")
    assert result.passed


def test_primary_key_check_rejects_duplicates():
    df = pd.DataFrame({"id": [1, 1, 2]})
    result = check_primary_key_unique(df, ["id"], "id_pk")
    assert not result.passed
    assert result.details["duplicate_rows"] == 2


def test_foreign_key_check_detects_missing_parent_keys():
    child = pd.DataFrame({"customer_id": [1, 2, 99]})
    parent = pd.DataFrame({"customer_id": [1, 2, 3]})
    result = check_foreign_key_integrity(
        child, "customer_id", parent, "customer_id", "customer_fk", allow_nulls=False
    )
    assert not result.passed
    assert result.details["missing_count"] == 1
