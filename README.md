# Supply Chain Data Warehouse & BI Platform

> **End-to-end data engineering project** that transforms a deliberately messy, multi-sheet supply-chain workbook into a validated dimensional data warehouse, analytics marts, and an interactive BI dashboard.

<p align="center">

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python\&logoColor=white)](https://www.python.org/)
[![Apache Airflow](https://img.shields.io/badge/Apache%20Airflow-2.9.3-017CEE?logo=apacheairflow\&logoColor=white)](https://airflow.apache.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker\&logoColor=white)](https://www.docker.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-BI%20Dashboard-FF4B4B?logo=streamlit\&logoColor=white)](https://streamlit.io/)
[![Tests](https://img.shields.io/badge/Tests-3%20passing-brightgreen)](#testing)

</p>

---

## 🔗 Local Services

| Service                 | URL                   | Purpose                                   |
| ----------------------- | --------------------- | ----------------------------------------- |
| **Apache Airflow**      | http://localhost:8080 | Workflow orchestration and DAG management |
| **Streamlit Dashboard** | http://localhost:8501 | Interactive supply-chain analytics        |

> **Note:** These URLs are available when the corresponding local services are running.

---

## Table of Contents

* [Project Overview](#-project-overview)
* [Data Model](#-data-model)
* [Data Cleaning & Quality Engineering](#-data-cleaning--quality-engineering)
* [Airflow Pipeline](#-airflow-pipeline)
* [Dashboard](#-dashboard)
* [Technology Stack](#-technology-stack)
* [Repository Structure](#-repository-structure)
* [Getting Started](#-getting-started)
* [Run with Airflow + Docker](#-run-with-airflow--docker)
* [Incremental Update Demo](#-incremental-update-demo)
* [Reset Generated Data](#-reset-generated-data)
* [Testing](#-testing)
* [Engineering Highlights](#-engineering-highlights)
* [Future Improvements](#-future-improvements)
* [Portfolio Summary](#-portfolio-summary)

---

# Project Overview

This project demonstrates a complete **supply-chain data engineering and analytics workflow**.

The pipeline takes a deliberately imperfect, multi-sheet Excel workbook and processes it through:

```text
Raw Excel Workbook
        │
        ▼
Data Cleaning & Validation
        │
        ▼
Staging CSVs
        │
        ▼
Dimensional Data Warehouse
        │
        ├──────────────► Data Quality Reports
        │
        ▼
Analytics Marts
        │
        ▼
Streamlit BI Dashboard
```

Apache Airflow provides orchestration for the major transformation stages, while a local execution path is also available for experimentation and reproducibility.

### Architecture

```mermaid
flowchart TD
    A["Raw Supply-Chain Workbook<br/>12 Excel source tables"]
    B["Data Cleaning & Validation<br/>Types • IDs • Nulls • FKs<br/>Business-rule correction"]
    C["Staging Layer<br/>One CSV per source table"]

    D["Dimensional DWH<br/>5 Dimensions • 3 Fact Tables"]
    E["Data Quality<br/>PK / FK / Type / Range<br/>JSON Reports"]

    F["Analytics Marts<br/>Sales • Purchasing • Inventory"]
    G["Streamlit BI App<br/>KPIs • Trends<br/>Operational Views"]

    H["Apache Airflow<br/>Orchestration"]

    A --> B
    B --> C
    C --> D
    C --> E
    D --> F
    F --> G

    H -.-> B
    H -.-> C
    H -.-> D
    H -.-> F
```

### Why This Project Is Interesting

The source workbook is intentionally imperfect. The pipeline therefore does more than simply move data:

**Profile → Clean → Validate → Model → Publish**

The transformation process is designed to keep data cleaning and quality decisions **explicit, auditable, and reproducible**.

The repository provides two execution paths:

* **Manual/local execution** for experimentation and development.
* **Apache Airflow orchestration** for demonstrating workflow management.

> **Architecture note:** The analytical warehouse artifacts are intentionally file-backed CSVs so the project remains self-contained and easy to reproduce. PostgreSQL in Docker is used for Airflow's metadata database; it is **not** presented as the analytical warehouse itself.

> **Public-repository data note:** Supplier contact fields in the included workbook have been sanitized/redacted for public portfolio use. The pipeline structure and analytical fields are preserved.

---

# Data Model

The warehouse follows a **dimensional/star-schema design** with role-playing date relationships.

![Supply Chain DWH Schema](docs/dwh_schema.png)

## Dimensions

| Dimension       | Purpose                                                                                 |
| --------------- | --------------------------------------------------------------------------------------- |
| `dim_date`      | Shared calendar dimension for order, shipment, purchasing, delivery, and snapshot dates |
| `dim_product`   | Product, category, label, and pricing attributes                                        |
| `dim_customer`  | Customer segment, geography, and market attributes                                      |
| `dim_supplier`  | Supplier identity, geography, rating, and payment terms                                 |
| `dim_warehouse` | Warehouse identity, geography, and capacity                                             |

## Fact Tables

| Fact                       | Grain                                      | Main Measures                                                  |
| -------------------------- | ------------------------------------------ | -------------------------------------------------------------- |
| `fact_sales_order_line`    | One row per `order_item_id`                | Quantity, price, discount, sales amount, profit ratio          |
| `fact_purchase_order_line` | One row per `purchase_order_item_id`       | Ordered/received quantity, unit cost, total cost, lead time    |
| `fact_inventory_snapshot`  | One row per snapshot × product × warehouse | On-hand quantity, reorder point, reorder quantity, restock age |

## Analytics Marts

The warehouse is transformed into analytical marts designed around specific business questions:

### `order_mart`

Sales and demand analysis with customer/product attributes and shipping metrics.

### `purchase_mart`

Supplier performance, delivery delay, fill rate, and purchasing analysis.

### `inventory_management_mart`

Stock health, inventory value, reorder urgency, supplier mapping, and risk scoring.

---

# Data Cleaning & Quality Engineering

The raw workbook contains:

* **12 source tables**
* **66,772 source records**

The cleaning layer performs explicit, auditable transformations across the source data.

### Cleaning & Validation Operations

* ID format validation using regular expressions
* Foreign-key validation across related source tables
* Numeric and date type coercion
* Negative-value handling for quantities and monetary fields
* Missing-value imputation using documented median/mode rules where appropriate
* Email and phone normalization
* Geographic and categorical standardization
* Delivery-date sequence validation
* Recalculation of inconsistent monetary totals
* Duplicate business-key detection
* Post-build primary-key and foreign-key checks

### Handling Corrupted Source Data

A notable source-data issue is a corrupted `order_id` repeated across hundreds of rows.

Because the source does not contain enough information to reconstruct the original IDs deterministically, the cleaning layer:

1. Keeps the first occurrence.
2. Discards the duplicated records.
3. Logs the discarded duplicates.
4. Prevents the duplicate keys from silently producing many-to-many joins and inflated fact tables.

This makes the data-quality decision **explicit rather than hidden inside downstream transformations**.

## Verified Cleaning Results

During a verified pipeline run, the cleaner detected and handled:

| Issue                                                         |    Records |
| ------------------------------------------------------------- | ---------: |
| Duplicate `order_id` rows removed                             |    **432** |
| Products with invalid category references removed             |     **63** |
| Product-supplier rows with invalid product references removed |    **106** |
| Inventory rows with invalid product references removed        |    **172** |
| Order-item rows with invalid order references removed         |  **1,931** |
| Order-item rows with invalid product references removed       | **11,035** |
| Order-item sales/total inconsistencies corrected              |  **2,672** |
| Purchase-item total-cost inconsistencies recomputed           |    **999** |

The pipeline also produces machine-readable JSON quality reports under:

```text
data/quality/
```

Generated quality artifacts are intentionally excluded from Git.

---

# ⚙️ Airflow Pipeline

The project includes an Apache Airflow DAG for orchestrating the warehouse workflow.

## Main DAG

```text
supply_chain_dwh_pipeline

Cleaning
   ↓
Staging
   ↓
Dimensions
   ↓
Facts
   ↓
Analytics Marts
```

The main DAG executes the same transformation stages represented in the local pipeline.

### Incremental Demo DAG

The project also includes:

```text
supply_chain_demo_incremental
```

which demonstrates a controlled incremental update workflow:

```text
Reserved incremental data
        ↓
Append to active staging
        ↓
Rebuild sales/purchase facts
        ↓
Rebuild affected marts
        ↓
Apply inventory change
        ↓
Refresh inventory mart
        ↓
Dashboard reflects new KPIs
```

### Airflow UI

**Open Airflow:** http://localhost:8080

Once the Docker environment is running, the DAGs can be managed from the Airflow interface.

---

# Dashboard

The Streamlit application provides four analytical views.

**Open Dashboard:** http://localhost:8501

## 1. Executive Overview

High-level inventory KPIs including:

* Total inventory units
* Inventory value
* Low-stock lines
* Overstock lines
* Average supplier rating
* Warehouse/category risk hotspots

## 2. Reorder & Stock Health

Operational inventory analysis using:

* Quantity vs. reorder-point scatter plots
* Reorder urgency
* Restock staleness
* Stock-status classification
* Reorder risk scoring

## 3. Purchasing & Supplier Performance

Supplier and procurement analysis covering:

* Fill rate
* Late-delivery rate
* Average delivery delay
* Supplier comparison
* Delayed purchase-order evidence

## 4. Sales & Demand Trends

Sales analysis covering:

* Weekly sales trends
* Category performance
* Product demand
* Shipping performance
* Market/customer filters
* Operational transaction-level evidence

---

# Technology Stack

| Technology               | Role                                           |
| ------------------------ | ---------------------------------------------- |
| **Python**               | Data engineering and transformation logic      |
| **Pandas / NumPy**       | Data processing and analytical transformations |
| **OpenPyXL**             | Excel ingestion and workbook generation        |
| **Apache Airflow 2.9.3** | Workflow orchestration                         |
| **PostgreSQL**           | Airflow metadata database                      |
| **Docker Compose**       | Reproducible Airflow/PostgreSQL environment    |
| **Streamlit**            | Interactive BI dashboard                       |
| **Plotly**               | Interactive visualizations                     |
| **Pytest**               | Automated unit tests                           |

---

# 📁 Repository Structure

The repository is organized into modular components for data ingestion, cleaning, staging, dimensional data warehousing, analytics marts, quality validation, Airflow orchestration, and dashboarding.

```text
supply-chain-data-warehouse-portfolio-ready/
│
├── airflow/
│   ├── dags/
│   │   ├── supply_chain_dwh_pipeline.py
│   │   └── supply_chain_demo_incremental.py
│   ├── logs/                         # Runtime Airflow logs
│   └── plugins/                      # Airflow plugins
│
├── dashboard/
│   └── app.py                        # Streamlit analytics dashboard
│
├── data/
│   └── raw/
│       └── supply_chain_data_dirty.xlsx
│
├── docs/
│   └── dwh_schema.png                # Data warehouse schema diagram
│
├── scripts/
│   ├── clean/
│   │   └── clean_data.py             # Data cleaning and preparation
│   │
│   ├── common/
│   │   ├── config.py                 # Shared configuration
│   │   ├── utils_io.py               # Input/output utilities
│   │   └── utils_quality.py          # Data quality utilities
│   │
│   ├── demo/
│   │   ├── activate_base_staging.py
│   │   ├── apply_incremental_append.py
│   │   ├── reserve_incremental_split.py
│   │   └── tweak_inventory_for_demo.py
│   │                                  # Incremental pipeline demonstration
│   │
│   ├── dwh/
│   │   ├── build_dim_*.py
│   │   ├── build_fact_*.py
│   │   └── build_*_mart.py
│   │                                  # DWH dimensions, facts & marts
│   │
│   └── staging/
│       └── export_clean_excel_to_staging_csv.py
│                                      # Excel → staging CSV export
│
├── tests/
│   └── test_quality.py                # Automated data quality tests
│
├── run_pipeline.sh                    # Local end-to-end pipeline
├── clean_data.sh                      # Remove generated data
├── start-docker-app.sh                # Start Docker + Airflow + dashboard
├── stop-docker-app.sh                 # Stop Docker environment
├── clean-docker-app.sh                # Full Docker environment reset
│
├── docker-compose.yml                 # Container orchestration
│
├── .env.example                       # Environment configuration template
├── .gitignore
├── LICENSE
├── pytest.ini
├── README.md
└── requirements.txt
```

## 🗂️ Directory Responsibilities

| Directory          | Purpose                                                     |
| ------------------ | ----------------------------------------------------------- |
| `airflow/`         | Airflow DAGs, orchestration configuration, and runtime logs |
| `dashboard/`       | Streamlit-based analytics dashboard                         |
| `data/raw/`        | Original source Excel dataset                               |
| `data/clean/`      | Cleaned and validated source data                           |
| `data/staging/`    | Normalized staging CSV datasets                             |
| `data/dwh/`        | Dimension and fact tables forming the core warehouse        |
| `data/dwh_mart/`   | Analytics-ready business marts                              |
| `data/quality/`    | Automated data quality and validation reports               |
| `docs/`            | Architecture and data warehouse documentation               |
| `scripts/clean/`   | Data cleaning logic                                         |
| `scripts/common/`  | Shared configuration and utility functions                  |
| `scripts/demo/`    | Incremental update demonstration utilities                  |
| `scripts/dwh/`     | Dimension, fact, and mart construction                      |
| `scripts/staging/` | Staging-layer data preparation                              |
| `tests/`           | Automated tests for pipeline and data quality               |

## Data Flow

The directory structure reflects the project's end-to-end data engineering workflow:

```text
                    ┌──────────────────────┐
                    │   Raw Excel Source   │
                    │      data/raw/       │
                    └──────────┬───────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │   Data Cleaning      │
                    │     data/clean/      │
                    └──────────┬───────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │      Staging         │
                    │   data/staging/      │
                    └──────────┬───────────┘
                               │
                               ▼
             ┌──────────────────────────────────┐
             │       Data Warehouse             │
             │          data/dwh/               │
             │                                  │
             │  Dimensions + Fact Tables        │
             └────────────────┬─────────────────┘
                              │
                              ▼
                    ┌──────────────────────┐
                    │    Analytics Marts   │
                    │    data/dwh_mart/    │
                    └──────────┬───────────┘
                               │
                 ┌─────────────┴─────────────┐
                 ▼                           ▼
       ┌──────────────────┐        ┌──────────────────┐
       │ Quality Reports  │        │ Streamlit        │
       │ data/quality/    │        │ Dashboard        │
       └──────────────────┘        └──────────────────┘
```

The same pipeline can be executed locally through `run_pipeline.sh` or orchestrated through the Airflow DAGs under `airflow/dags/`.

## 🧹 Generated & Runtime Files

The repository may contain directories and files generated during local development or execution, including:

```text
airflow/logs/
logs/
streamlit.log
streamlit.pid
__pycache__/
venv/
```

These are **runtime or local-development artifacts**, not core application source code. They should be excluded from version control through `.gitignore`.

## 📦 Data Directory

Only the original source dataset is included in the repository:

```text
data/
└── raw/
    └── supply_chain_data_dirty.xlsx
```

The remaining data layers are generated automatically when the pipeline is executed and are intentionally excluded from Git:

```text
data/
├── clean/
├── staging/
├── dwh/
├── dwh_mart/
└── quality/
```

These directories contain processed datasets, warehouse tables, analytics marts, and data quality reports produced from the raw Excel source.

They are recreated by the pipeline and can be reset using:

```bash
./clean_data.sh
```

For a complete Docker environment reset, use:

```bash
./clean-docker-app.sh
```

This structure keeps the project modular and makes the progression from **raw data → cleaned data → staging → warehouse → analytics → quality validation → dashboard** easy to understand and reproduce.

---

# 🚀 Getting Started

This project can be run in two ways:

* **Local Pipeline** — execute the complete data warehouse workflow directly from the command line.
* **Airflow + Docker** — run the pipeline in a containerized environment with Airflow orchestration and a Streamlit dashboard.

---

## Prerequisites

Before running the project, make sure the following are installed:

* **Python 3.10+**
* **Docker Engine**
* **Docker Compose**
* **Git**

For the Docker-based workflow, Linux/WSL is recommended for the shell scripts and permission management.

---

## 1. Clone the Repository

```bash
git clone https://github.com/SM-Hussain08/supply-chain-data-warehouse.git
cd supply-chain-data-warehouse
```

---

## 2. Create a Python Environment and Make Scripts executable

For local execution, create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Upgrade `pip` and install the project dependencies:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Grant execution permissions to the project control scripts:

```bash
chmod +x *.sh
```

Run this once before using the scripts for the first time.

---

# 💻 Run the Pipeline Locally

The local workflow provides a simple way to execute the complete data engineering pipeline without Airflow.

## 3. Execute the Complete Pipeline

Run:

```bash
./run_pipeline.sh
```

The script executes the complete transformation workflow:

```text
Raw Excel Data
      ↓
Data Cleaning & Validation
      ↓
Staging CSVs
      ↓
Dimension Tables
      ↓
Fact Tables
      ↓
Analytics Marts
      ↓
Data Quality Reports
```

The generated datasets, warehouse tables, analytics outputs, and quality reports are stored under:

```text
data/
```

This provides a reproducible end-to-end local execution path for development and testing.

---

## 4. Launch the Streamlit Dashboard

After generating the analytical datasets, launch the dashboard with:

```bash
streamlit run dashboard/app.py
```

Streamlit will display the local URL in the terminal.

For the Docker-based deployment, the dashboard is exposed at:

```text
http://localhost:8501
```

The dashboard provides an interactive interface for exploring the processed supply-chain analytics.

---

## 5. Reset Generated Data

To remove generated pipeline outputs and return the project to a clean state:

```bash
./clean_data.sh
```

This is useful when testing the pipeline from a fresh starting point or validating that the entire workflow can reproduce its outputs.

---

# 🐳 Run with Airflow + Docker

The Docker workflow provides a more production-oriented execution environment by combining **Apache Airflow**, **PostgreSQL**, and **Streamlit** into a containerized stack.

Automation scripts are provided to simplify environment setup, startup, shutdown, and cleanup.

---

## 1. Make Scripts Executable

Grant execution permissions to the project control scripts:

```bash
chmod +x *.sh
```

Run this once before using the scripts for the first time.

---

## 2. Configure the Environment

Create the environment configuration file:

```bash
cp .env.example .env
```

Set the Airflow user ID:

```bash
sed -i "s/^AIRFLOW_UID=.*/AIRFLOW_UID=$(id -u)/" .env
```

Review `.env` before starting the environment if you need to customize credentials or other configuration values.

---

## 3. Start the Complete Environment

Launch the full Docker environment with:

```bash
./start-docker-app.sh
```

The startup script automates the environment initialization process, including:

* Docker service startup
* Required directory permission setup
* Airflow health monitoring
* Waiting for Airflow to become ready
* Starting the Streamlit dashboard in the background

Once the environment is ready, access the services at:

| Service                 | URL                   |
| ----------------------- | --------------------- |
| **Airflow UI**          | http://localhost:8080 |
| **Streamlit Dashboard** | http://localhost:8501 |

Use the Airflow credentials configured in `.env`.

---

## 4. Trigger the Main Airflow DAG

Open the Airflow web interface:

```text
http://localhost:8080
```

Locate and trigger:

```text
supply_chain_dwh_pipeline
```

The DAG orchestrates the complete data warehouse workflow:

```text
Source Data
    ↓
Cleaning & Validation
    ↓
Staging
    ↓
Dimensions
    ↓
Facts
    ↓
Analytics Marts
    ↓
Quality Validation
```

This provides an automated and observable alternative to running the pipeline directly through `run_pipeline.sh`.

---

## 5. Stop the Docker Environment

To stop the Docker services and Streamlit dashboard while preserving database data:

```bash
./stop-docker-app.sh
```

This is the recommended option when you plan to resume development or pipeline execution later.

---

## 6. Full Reset & Clean

To completely reset the Docker environment:

```bash
./clean-docker-app.sh
```

The cleanup script is designed to:

* Stop the Docker services
* Terminate background processes
* Remove Docker volumes
* Clear Airflow logs
* Execute `clean_data.sh`
* Remove generated datasets and pipeline outputs

Use this when you want to reproduce the project from a clean state.

---

# Execution Options

The project supports two complementary execution modes:

| Mode                 | Command                 | Best For                                     |
| -------------------- | ----------------------- | -------------------------------------------- |
| **Local Pipeline**   | `./run_pipeline.sh`     | Development, debugging, and testing          |
| **Airflow + Docker** | `./start-docker-app.sh` | Orchestration and production-style execution |

The local workflow provides a fast development loop, while the Docker + Airflow workflow demonstrates how the same data warehouse pipeline can be operationalized using workflow orchestration and containerization.

---

# Quick Command Reference

### Local

```bash
# Run pipeline
./run_pipeline.sh

# Launch dashboard
streamlit run dashboard/app.py

# Reset generated data
./clean_data.sh
```

### Docker + Airflow

```bash
# Make scripts executable
chmod +x *.sh

# Configure environment
cp .env.example .env
sed -i "s/^AIRFLOW_UID=.*/AIRFLOW_UID=$(id -u)/" .env

# Start complete environment
./start-docker-app.sh

# Stop environment
./stop-docker-app.sh

# Full reset
./clean-docker-app.sh
```

---

## 🌐 Service URLs

When running the Docker environment:

* **Airflow:** http://localhost:8080
* **Streamlit Dashboard:** http://localhost:8501

The Airflow interface provides visibility into DAG execution, task status, logs, retries, and pipeline orchestration, while the Streamlit application provides an interactive view of the resulting supply-chain analytics.

---

# Incremental Update Demo

After the main pipeline has generated staging data:

```bash
python3 -m scripts.demo.reserve_incremental_split
python3 -m scripts.demo.activate_base_staging
```

Then either trigger the Airflow DAG:

```text
supply_chain_demo_incremental
```

or run the demo steps locally:

```bash
python3 -m scripts.demo.apply_incremental_append
python3 -m scripts.dwh.build_fact_sales_order_line
python3 -m scripts.dwh.build_fact_purchase_order_line
python3 -m scripts.dwh.build_purchase_mart
python3 -m scripts.dwh.build_order_mart
python3 -m scripts.demo.tweak_inventory_for_demo
python3 -m scripts.dwh.build_fact_inventory_snapshot
python3 -m scripts.dwh.build_inventory_management_mart
```

Refresh the dashboard using **Refresh dashboard data** to see the updated metrics.

---

# Reset Generated Data

The repository deliberately keeps generated artifacts out of Git.

To return to a clean state:

```bash
./clean_data.sh
```

This removes:

* Generated cleaning outputs
* Staging files
* Warehouse CSVs
* Analytics marts
* Quality reports
* Logs

while preserving the raw source workbook.

---

# Testing

Run the unit tests with:

```bash
python3 -m pytest -q
```

The current test suite validates core data-quality utilities including:

* Primary-key uniqueness
* Duplicate-key detection
* Foreign-key integrity checks

**Current status: 3 tests passing**

---

# ⭐ Engineering Highlights

This project goes beyond dashboard development and demonstrates practical data-engineering concepts across the full pipeline.

### 🔹 ETL / ELT Pipeline Design

```text
Raw
 ↓
Clean
 ↓
Staging
 ↓
Dimensional Warehouse
 ↓
Analytics Marts
```

### 🔹 Dimensional Modeling

* Dimensions and fact tables
* Surrogate keys
* Shared date dimension
* Explicit fact-table grain
* Star-schema organization

### 🔹 Data Quality Engineering

* Reusable PK/FK checks
* Type and range validation
* Duplicate detection
* Machine-readable JSON quality reports

### 🔹 Data Cleansing

* Type normalization
* Invalid-reference filtering
* Missing-value handling
* Monetary consistency correction
* Duplicate-key handling
* Geographic and categorical standardization

### 🔹 Workflow Orchestration

* Apache Airflow DAGs
* Task-based pipeline execution
* Separate main and incremental workflows

### 🔹 Incremental Processing

A controlled holdout/append workflow demonstrates how new data can be introduced into the existing pipeline and reflected in downstream marts and dashboard metrics.

### 🔹 BI-Ready Modeling

The analytical marts are designed around dashboard questions rather than simply exposing the original raw-table structure.

### 🔹 Reproducibility

The project includes:

* Docker configuration
* Python requirements
* Deterministic scripts
* Reset tooling
* Automated tests
* Local and Airflow execution paths

---

# Future Improvements

Possible next iterations include:

* Replace CSV warehouse storage with PostgreSQL/Parquet/Delta Lake for larger-scale workloads.
* Add a dedicated data-quality gate that fails the Airflow DAG when critical checks fail.
* Add CI with GitHub Actions for tests and linting.
* Add data lineage documentation and automated schema tests.
* Containerize the Streamlit dashboard as part of the Compose stack.
* Add historical inventory snapshots instead of only the current run snapshot.

---

# Portfolio Summary

> **Built an end-to-end supply-chain data warehouse and BI platform using Python, Pandas, Apache Airflow, Docker, and Streamlit. Designed a dimensional star schema, implemented auditable data cleaning and PK/FK quality checks, generated sales, purchasing, and inventory marts, and added an incremental-processing demo for dashboard updates.**

This project demonstrates the complete path from **messy source data → data quality → dimensional modeling → orchestration → analytics → BI**.

---

# Author

**Syed Muhammad Hussain**

`Data Engineering` • `Analytics` • `Python` • `SQL` • `Airflow` • `Docker`
