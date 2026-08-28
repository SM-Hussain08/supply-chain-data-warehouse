#!/usr/bin/env bash
set -euo pipefail

# Remove generated pipeline artifacts while preserving the raw source workbook.
rm -rf \
  data/clean \
  data/staging \
  data/staging_base \
  data/staging_incremental \
  data/dwh \
  data/dwh_mart \
  data/quality \
  logs \
  airflow/logs

echo "✅ Generated data, reports, and runtime logs removed."
echo "   Preserved: data/raw/supply_chain_data_dirty.xlsx"
