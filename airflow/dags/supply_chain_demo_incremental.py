"""
airflow/dags/supply_chain_demo_incremental.py

Demo DAG to show "real-time" dashboard updates:
1) Append held-back incremental staging data into data/staging/
2) Rebuild facts + marts (fast refresh)
3) (Optional) Tweak inventory to force visible low-stock/reorder changes
4) Rebuild inventory snapshot + inventory mart

This DAG assumes:
- You already ran reserve_incremental_split.py once
- You already copied staging_base/*.csv into data/staging/*.csv
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.task_group import TaskGroup


PROJECT_ROOT = "/opt/airflow/data-warehouse-project"


def run_module(task_id: str, module: str):
    return BashOperator(
        task_id=task_id,
        bash_command=f"cd {PROJECT_ROOT} && python3 -m {module}",
    )


default_args = {
    "owner": "hussain",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=1),
}


with DAG(
    dag_id="supply_chain_demo_incremental",
    default_args=default_args,
    description="Demo: apply incremental staging + rebuild marts for Streamlit real-time update",
    start_date=datetime(2026, 1, 1),
    schedule_interval=None,
    catchup=False,
    tags=["demo", "incremental", "dwh"],
) as dag:

    # -------------------------
    # Group 1: Apply incremental
    # -------------------------
    with TaskGroup(group_id="demo_step_1_incremental", tooltip="Append incremental staging rows") as demo_inc:
        apply_incremental = run_module(
            task_id="apply_incremental_append",
            module="scripts.demo.apply_incremental_append",
        )

    # -------------------------
    # Group 2: Rebuild facts/marts affected by incremental
    # -------------------------
    with TaskGroup(group_id="demo_step_2_rebuild_sales_purchase", tooltip="Rebuild sales + purchase facts/marts") as rebuild_txn:
        # Facts impacted by new orders / purchase_orders
        fact_sales = run_module("build_fact_sales_order_line", "scripts.dwh.build_fact_sales_order_line")
        fact_po = run_module("build_fact_purchase_order_line", "scripts.dwh.build_fact_purchase_order_line")

        # Marts impacted
        purchase_mart = run_module("build_purchase_mart", "scripts.dwh.build_purchase_mart")
        order_mart = run_module("build_order_mart", "scripts.dwh.build_order_mart")

        # Chain (clear UI)
        fact_sales >> fact_po >> purchase_mart >> order_mart

    # -------------------------
    # Group 3: Optional inventory tweak + rebuild inventory mart
    # -------------------------
    with TaskGroup(group_id="demo_step_3_inventory_change", tooltip="Force inventory KPI change + rebuild") as inv_change:
        tweak_inventory = run_module(
            task_id="tweak_inventory_for_demo",
            module="scripts.demo.tweak_inventory_for_demo",
        )

        fact_inventory = run_module(
            task_id="build_fact_inventory_snapshot",
            module="scripts.dwh.build_fact_inventory_snapshot",
        )

        inventory_mart = run_module(
            task_id="build_inventory_management_mart",
            module="scripts.dwh.build_inventory_management_mart",
        )

        tweak_inventory >> fact_inventory >> inventory_mart

    # -------------------------
    # Dependencies between groups
    # -------------------------
    demo_inc >> rebuild_txn >> inv_change
