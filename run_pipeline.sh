#!/usr/bin/env bash
set -euo pipefail

python3 -m scripts.clean.clean_data
python3 -m scripts.staging.export_clean_excel_to_staging_csv

python3 -m scripts.dwh.build_dim_date
python3 -m scripts.dwh.build_dim_product
python3 -m scripts.dwh.build_dim_customer
python3 -m scripts.dwh.build_dim_supplier
python3 -m scripts.dwh.build_dim_warehouse

python3 -m scripts.dwh.build_fact_inventory_snapshot
python3 -m scripts.dwh.build_fact_sales_order_line
python3 -m scripts.dwh.build_fact_purchase_order_line

python3 -m scripts.dwh.build_purchase_mart
python3 -m scripts.dwh.build_order_mart
python3 -m scripts.dwh.build_inventory_management_mart

echo ""
echo "✅ End-to-end local pipeline completed successfully."
