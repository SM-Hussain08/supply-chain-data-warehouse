"""Replace active staging CSVs with the reserved incremental-demo base dataset."""

from __future__ import annotations

from scripts.common.config import PATHS
from scripts.common.utils_io import ensure_dir, read_csv, write_csv


def main() -> None:
    base_dir = PATHS.PROJECT_ROOT / "data" / "staging_base"
    if not base_dir.exists():
        raise FileNotFoundError(
            "staging_base not found. Run: python -m scripts.demo.reserve_incremental_split"
        )

    ensure_dir(PATHS.STAGING_DIR)
    files = sorted(base_dir.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No CSV files found in {base_dir}")

    for src in files:
        write_csv(read_csv(src), PATHS.STAGING_DIR / src.name)

    marker = PATHS.STAGING_DIR / ".incremental_applied"
    marker.unlink(missing_ok=True)
    print(f"✅ Activated demo base staging from {base_dir}")


if __name__ == "__main__":
    main()
