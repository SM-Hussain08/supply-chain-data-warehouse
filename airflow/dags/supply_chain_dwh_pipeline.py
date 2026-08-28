"""
airflow/dags/supply_chain_dwh_pipeline.py

Main end-to-end DWH pipeline DAG:
- Clean raw Excel -> clean Excel
- Export clean Excel -> staging CSVs
- Build dimensions
- Build facts
- Build marts

Graph view:
cleaning -> staging -> dimensions -> facts -> marts

Run scripts using: python -m scripts....
This avoids "No module named 'scripts'" issues.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.task_group import TaskGroup


# -------------------------
# Repo paths (important)
# -------------------------
# Adjust only if your Airflow container mounts the repo somewhere else.
# The repository is mounted at this path inside the Airflow containers.
PROJECT_ROOT = "/opt/airflow/data-warehouse-project"


def run_module(task_id: str, module: str):
    return BashOperator(
        task_id=task_id,
        bash_command=f"cd {PROJECT_ROOT} && python3 -m {module}",
    )


# -------------------------
# DAG defaults
# -------------------------
default_args = {
    "owner": "hussain",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="supply_chain_dwh_pipeline",
    default_args=default_args,
    description="Supply Chain DWH pipeline (CSV-based marts for Streamlit BI)",
    start_date=datetime(2026, 1, 1),
    schedule_interval=None,  # manual trigger (best for demos)
    catchup=False,
    tags=["dwh", "supply_chain", "demo"],
) as dag:

    # -------------------------
    # Group 1: Cleaning
    # -------------------------
    with TaskGroup(group_id="cleaning", tooltip="Clean raw Excel -> clean Excel") as cleaning:
        # If your clean_data.py lives somewhere else, update module path.
        # If it's scripts/clean/clean_data.py then module is scripts.clean.clean_data
        clean_data = run_module(
            task_id="clean_data",
            module="scripts.clean.clean_data",
        )

    # -------------------------
    # Group 2: Staging
    # -------------------------
    with TaskGroup(group_id="staging", tooltip="Export clean Excel -> staging CSVs") as staging:
        export_staging = run_module(
            task_id="export_clean_excel_to_staging_csv",
            module="scripts.staging.export_clean_excel_to_staging_csv",
        )

    # -------------------------
    # Group 3: Dimensions
    # -------------------------
    with TaskGroup(group_id="dimensions", tooltip="Build dimension tables") as dimensions:
        dim_date = run_module("build_dim_date", "scripts.dwh.build_dim_date")
        dim_product = run_module("build_dim_product", "scripts.dwh.build_dim_product")
        dim_customer = run_module("build_dim_customer", "scripts.dwh.build_dim_customer")
        dim_supplier = run_module("build_dim_supplier", "scripts.dwh.build_dim_supplier")
        dim_warehouse = run_module("build_dim_warehouse", "scripts.dwh.build_dim_warehouse")

        # sequential chain inside group (so Graph shows order clearly)
        dim_date >> dim_product >> dim_customer >> dim_supplier >> dim_warehouse

    # -------------------------
    # Group 4: Facts
    # -------------------------
    with TaskGroup(group_id="facts", tooltip="Build fact tables") as facts:
        fact_inventory = run_module("build_fact_inventory_snapshot", "scripts.dwh.build_fact_inventory_snapshot")
        fact_sales = run_module("build_fact_sales_order_line", "scripts.dwh.build_fact_sales_order_line")
        fact_po = run_module("build_fact_purchase_order_line", "scripts.dwh.build_fact_purchase_order_line")

        fact_inventory >> fact_sales >> fact_po

    # -------------------------
    # Group 5: Marts
    # -------------------------
    with TaskGroup(group_id="marts", tooltip="Build BI marts") as marts:
        purchase_mart = run_module("build_purchase_mart", "scripts.dwh.build_purchase_mart")
        order_mart = run_module("build_order_mart", "scripts.dwh.build_order_mart")
        inventory_mart = run_module("build_inventory_management_mart", "scripts.dwh.build_inventory_management_mart")

        purchase_mart >> order_mart >> inventory_mart

    # -------------------------
    # Pipeline dependencies
    # -------------------------
    cleaning >> staging >> dimensions >> facts >> marts
