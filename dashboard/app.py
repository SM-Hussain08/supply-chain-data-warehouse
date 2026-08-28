# dashboard/app.py
# Run: streamlit run dashboard/app.py
#
# This Streamlit BI app reads the generated analytics marts:
# - data/dwh_mart/inventory_management_mart.csv
# - data/dwh_mart/purchase_mart.csv
# - data/dwh_mart/order_mart.csv
#
# Pages:
# 1) Executive Overview
# 2) Reorder & Stock Health
# 3) Purchasing & Supplier Performance (Time Slicer)
# 4) Sales & Demand Trends (Time Slicer)

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st

# Plotly for professional visuals
import plotly.express as px
import plotly.graph_objects as go


# -----------------------------
# App config + styling
# -----------------------------
st.set_page_config(
    page_title="Inventory Management BI Dashboard",
    page_icon="📦",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
MART_DIR = PROJECT_ROOT / "data" / "dwh_mart"

INV_MART_PATH = MART_DIR / "inventory_management_mart.csv"
PURCHASE_MART_PATH = MART_DIR / "purchase_mart.csv"
ORDER_MART_PATH = MART_DIR / "order_mart.csv"

PLOTLY_TEMPLATE = "plotly_white"
DEFAULT_TOPN = 15


def inject_css():
    st.markdown(
        """
        <style>
          /* Main container */
          .block-container { 
            padding-top: 1.2rem; 
            padding-bottom: 2.2rem; 
            background: #0f172a;
          }
          
          /* Typography */
          h1, h2, h3 { 
            letter-spacing: -0.02em; 
            color: #f8fafc;
          }
          
          .muted { 
            color: rgba(148, 163, 184, 0.8); 
          }
          
          /* Enhanced Card Styling */
          .card {
            border-radius: 16px;
            padding: 24px;
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4), 
                        0 0 0 1px rgba(148, 163, 184, 0.1);
            border: none;
            transition: all 0.3s ease;
            position: relative;
            overflow: hidden;
          }
          
          .card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(90deg, #8b5cf6 0%, #ec4899 100%);
            opacity: 0;
            transition: opacity 0.3s ease;
          }
          
          .card:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 30px rgba(0, 0, 0, 0.5),
                        0 0 0 1px rgba(139, 92, 246, 0.3);
          }
          
          .card:hover::before {
            opacity: 1;
          }
          
          /* KPI Styling */
          .kpi-title {
            font-size: 0.75rem;
            color: #94a3b8;
            margin-bottom: 8px;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            font-weight: 600;
          }
          
          .kpi-value {
            font-size: 2.25rem;
            font-weight: 800;
            background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin: 4px 0;
            line-height: 1.2;
          }
          
          .kpi-sub {
            font-size: 0.85rem;
            color: #cbd5e1;
            margin-top: 8px;
            display: flex;
            align-items: center;
            gap: 6px;
          }
          
          /* Enhanced Pills/Badges */
          .pill {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            border: 1px solid rgba(139, 92, 246, 0.3);
            background: linear-gradient(135deg, rgba(139, 92, 246, 0.15), rgba(236, 72, 153, 0.15));
            color: #e9d5ff;
            box-shadow: 0 2px 8px rgba(139, 92, 246, 0.2);
          }
          
          .pill.success {
            border-color: rgba(34, 197, 94, 0.3);
            background: linear-gradient(135deg, rgba(34, 197, 94, 0.15), rgba(34, 197, 94, 0.1));
            color: #86efac;
          }
          
          .pill.warning {
            border-color: rgba(251, 191, 36, 0.3);
            background: linear-gradient(135deg, rgba(251, 191, 36, 0.15), rgba(251, 191, 36, 0.1));
            color: #fde68a;
          }
          
          .pill.danger {
            border-color: rgba(239, 68, 68, 0.3);
            background: linear-gradient(135deg, rgba(239, 68, 68, 0.15), rgba(239, 68, 68, 0.1));
            color: #fca5a5;
          }
          
          /* Divider */
          .hr { 
            height: 1px; 
            background: linear-gradient(90deg, 
              transparent 0%, 
              rgba(148, 163, 184, 0.2) 50%, 
              transparent 100%);
            margin: 20px 0 24px;
            border: none;
          }
          
          /* Streamlit specific overrides */
          .stMetric {
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            padding: 20px;
            border-radius: 16px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(148, 163, 184, 0.1);
            transition: all 0.3s ease;
          }
          
          .stMetric:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 30px rgba(0, 0, 0, 0.5);
            border-color: rgba(139, 92, 246, 0.3);
          }
          
          .stMetric label {
            color: #94a3b8 !important;
            font-size: 0.75rem !important;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            font-weight: 600 !important;
          }
          
          .stMetric [data-testid="stMetricValue"] {
            color: #f8fafc !important;
            font-size: 2rem !important;
            font-weight: 800 !important;
          }
          
          .stMetric [data-testid="stMetricDelta"] {
            color: #cbd5e1 !important;
          }
          
          /* Chart containers */
          .stPlotlyChart {
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            border-radius: 16px;
            padding: 16px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(148, 163, 184, 0.1);
          }
          
          /* Sidebar styling */
          [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #1e293b 0%, #0f172a 100%);
            border-right: 1px solid rgba(148, 163, 184, 0.1);
          }
          
          [data-testid="stSidebar"] .stMarkdown {
            color: #f8fafc;
          }
          
          [data-testid="stSidebar"] label {
            color: #cbd5e1 !important;
            font-weight: 600;
          }
          
          /* Buttons */
          .stButton > button {
            background: linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%);
            color: white;
            border: none;
            border-radius: 10px;
            padding: 10px 20px;
            font-weight: 600;
            transition: all 0.3s ease;
            box-shadow: 0 4px 12px rgba(139, 92, 246, 0.3);
          }
          
          .stButton > button:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(139, 92, 246, 0.4);
          }
          
          /* Tab styling enhancement */
          .stTabs [data-baseweb="tab-list"] {
            gap: 12px;
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            padding: 16px;
            border-radius: 16px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(148, 163, 184, 0.1);
          }
          
          .stTabs [data-baseweb="tab"] {
            height: 56px;
            background: rgba(30, 41, 59, 0.6);
            border-radius: 12px;
            color: #cbd5e1;
            padding: 12px 24px;
            font-weight: 600;
            font-size: 0.95rem;
            border: 1px solid rgba(148, 163, 184, 0.1);
            transition: all 0.3s ease;
            backdrop-filter: blur(10px);
          }
          
          .stTabs [data-baseweb="tab"]:hover {
            background: rgba(30, 41, 59, 0.9);
            border-color: rgba(139, 92, 246, 0.4);
            transform: translateY(-2px);
          }
          
          .stTabs [aria-selected="true"] {
            background: linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%) !important;
            border-color: transparent !important;
            color: white !important;
            box-shadow: 0 8px 24px rgba(139, 92, 246, 0.4);
            transform: translateY(-2px);
          }
          
          /* Dataframe styling */
          .stDataFrame {
            border: 1px solid rgba(148, 163, 184, 0.1);
            border-radius: 12px;
            overflow: hidden;
          }
          
          /* Input fields */
          .stSelectbox > div > div,
          .stDateInput > div > div > input {
            background: rgba(30, 41, 59, 0.6) !important;
            border: 1px solid rgba(148, 163, 184, 0.2) !important;
            border-radius: 10px !important;
            color: #f8fafc !important;
          }
          
          /* Scrollbar */
          ::-webkit-scrollbar {
            width: 10px;
            height: 10px;
          }
          
          ::-webkit-scrollbar-track {
            background: #1e293b;
          }
          
          ::-webkit-scrollbar-thumb {
            background: linear-gradient(135deg, #8b5cf6, #ec4899);
            border-radius: 10px;
          }
          
          ::-webkit-scrollbar-thumb:hover {
            background: linear-gradient(135deg, #7c3aed, #db2777);
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_css()


# -----------------------------
# Helpers
# -----------------------------
def money(x: float) -> str:
    if pd.isna(x):
        return "—"
    # compact large numbers
    absx = abs(float(x))
    if absx >= 1e9:
        return f"${x/1e9:.2f}B"
    if absx >= 1e6:
        return f"${x/1e6:.2f}M"
    if absx >= 1e3:
        return f"${x/1e3:.2f}K"
    return f"${x:,.2f}"


def number(x: float) -> str:
    if pd.isna(x):
        return "—"
    absx = abs(float(x))
    if absx >= 1e9:
        return f"{x/1e9:.2f}B"
    if absx >= 1e6:
        return f"{x/1e6:.2f}M"
    if absx >= 1e3:
        return f"{x/1e3:.2f}K"
    return f"{x:,.0f}"


def pct(x: float) -> str:
    if pd.isna(x):
        return "—"
    return f"{x*100:.1f}%"


def safe_div(a: float, b: float) -> float:
    if b in (0, 0.0) or pd.isna(b):
        return np.nan
    return a / b


def kpi_card(title: str, value: str, sub: Optional[str] = None):
    sub_html = f'<div class="kpi-sub">{sub}</div>' if sub else ""
    st.markdown(
        f"""
        <div class="card">
          <div class="kpi-title">{title}</div>
          <div class="kpi-value">{value}</div>
          {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    df = pd.read_csv(path)

    # Parse common date columns if present
    for col in ["snapshot_date", "po_date", "expected_delivery_date", "actual_delivery_date", "order_date", "ship_date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    return df


# --- NEW SAFE IMPLEMENTATION ---
def check_and_load_data() -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    missing_files = [p for p in [INV_MART_PATH, PURCHASE_MART_PATH, ORDER_MART_PATH] if not p.exists()]
    
    if missing_files:
        st.warning("⚠️ Dashboard data is not available yet")
        st.write("The required data files have not been generated. Please run the data pipeline first.")
        
        st.markdown("**Option 1 — Run manually**")
        st.code("./run_pipeline.sh", language="bash")
        
        st.markdown("**Option 2 — Run through Airflow**")
        st.write("Open Airflow and trigger:")
        st.code("supply_chain_dwh_pipeline", language="text")
        
        st.info("Once the pipeline completes successfully, refresh this dashboard.")
        
        if st.button("🔄 Check again / Refresh"):
            st.rerun()
            
        st.stop()

    return (
        load_csv(INV_MART_PATH),
        load_csv(PURCHASE_MART_PATH),
        load_csv(ORDER_MART_PATH),
    )

inv_df, purchase_df, order_df = check_and_load_data()


# -----------------------------
# Sidebar: navigation + global filters
# -----------------------------
st.sidebar.markdown("### 📊 Navigation")
page = st.sidebar.radio(
    "Go to",
    [
        "Executive Overview",
        "Reorder & Stock Health",
        "Purchasing & Supplier Performance",
        "Sales & Demand Trends",
    ],
)

st.sidebar.markdown("### 🎛 Global Filters (Inventory)")
# Inventory filters apply to inventory pages; for other pages we’ll have page-specific filters too.

inv_snap_dates = sorted(inv_df["snapshot_date"].dropna().unique().tolist()) if "snapshot_date" in inv_df.columns else []
default_snap = inv_snap_dates[-1] if inv_snap_dates else None

snap_date = st.sidebar.selectbox(
    "Snapshot Date",
    options=inv_snap_dates,
    index=(len(inv_snap_dates) - 1) if inv_snap_dates else 0,
    disabled=(len(inv_snap_dates) == 0),
)

wh_options = ["All"] + sorted(inv_df["warehouse_name"].dropna().unique().tolist()) if "warehouse_name" in inv_df.columns else ["All"]
cat_options = ["All"] + sorted(inv_df["category_name"].dropna().unique().tolist()) if "category_name" in inv_df.columns else ["All"]
label_options = ["All"] + sorted(inv_df["label"].dropna().unique().tolist()) if "label" in inv_df.columns else ["All"]
supplier_options = ["All"] + sorted(inv_df["supplier_name"].dropna().unique().tolist()) if "supplier_name" in inv_df.columns else ["All"]
status_options = ["All"] + sorted(inv_df["stock_status"].dropna().unique().tolist()) if "stock_status" in inv_df.columns else ["All"]

sel_wh = st.sidebar.selectbox("Warehouse", options=wh_options, index=0)
sel_cat = st.sidebar.selectbox("Category", options=cat_options, index=0)
sel_label = st.sidebar.selectbox("Product Label", options=label_options, index=0)
sel_supplier = st.sidebar.selectbox("Supplier", options=supplier_options, index=0)
sel_stock_status = st.sidebar.selectbox("Stock Status", options=status_options, index=0)

st.sidebar.markdown('<div class="hr"></div>', unsafe_allow_html=True)

if st.sidebar.button("🔄 Refresh dashboard data", use_container_width=True):
    load_csv.clear()
    st.rerun()

st.sidebar.caption("Refresh after rebuilding the marts or running the incremental demo.")


def apply_inventory_filters(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "snapshot_date" in out.columns and snap_date is not None:
        out = out[out["snapshot_date"] == snap_date]
    if sel_wh != "All" and "warehouse_name" in out.columns:
        out = out[out["warehouse_name"] == sel_wh]
    if sel_cat != "All" and "category_name" in out.columns:
        out = out[out["category_name"] == sel_cat]
    if sel_label != "All" and "label" in out.columns:
        out = out[out["label"] == sel_label]
    if sel_supplier != "All" and "supplier_name" in out.columns:
        out = out[out["supplier_name"] == sel_supplier]
    if sel_stock_status != "All" and "stock_status" in out.columns:
        out = out[out["stock_status"] == sel_stock_status]
    return out


# -----------------------------
# Page: Executive Overview
# -----------------------------
def page_executive_overview():
    st.title("📦 Inventory Management — Executive Overview")
    st.markdown(
        "<span class='muted'>A high-level view of stock health, inventory value, and risk hotspots.</span>",
        unsafe_allow_html=True,
    )

    df = apply_inventory_filters(inv_df)

    # KPIs
    total_units = pd.to_numeric(df.get("quantity_on_hand", pd.Series(dtype=float)), errors="coerce").sum()
    total_value = pd.to_numeric(df.get("inventory_value", pd.Series(dtype=float)), errors="coerce").sum()
    low_count = int((df.get("stock_status", pd.Series(dtype=object)) == "LOW").sum())
    over_count = int((df.get("stock_status", pd.Series(dtype=object)) == "OVERSTOCK").sum())

    # Avg supplier rating from purchase mart (overall, not tied to inventory filters)
    avg_supplier_rating = pd.to_numeric(purchase_df.get("supplier_rating", pd.Series(dtype=float)), errors="coerce").mean()

    c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1, 1, 1.2])
    with c1:
        kpi_card("Total Inventory Units", number(total_units), "Sum of on-hand units")
    with c2:
        kpi_card("Total Inventory Value", money(total_value), "On-hand × list price")
    with c3:
        kpi_card("Low Stock Lines", f"{low_count:,}", "Below reorder point")
    with c4:
        kpi_card("Overstock Lines", f"{over_count:,}", "Above 2× reorder point")
    with c5:
        kpi_card("Avg Supplier Rating", f"{avg_supplier_rating:.2f}" if not pd.isna(avg_supplier_rating) else "—", "From supplier dimension")

    st.markdown('<div class="hr"></div>', unsafe_allow_html=True)

    left, right = st.columns([1.1, 0.9])

    # Chart: Low stock by warehouse
    with left:
        st.subheader("Low Stock Hotspots by Warehouse")
        if len(df) == 0:
            st.info("No data for current filters.")
        else:
            g = df.copy()
            g["is_low"] = (g["stock_status"] == "LOW").astype(int)
            by_wh = g.groupby("warehouse_name", as_index=False)["is_low"].sum().sort_values("is_low", ascending=False)

            fig = px.bar(
                by_wh,
                x="warehouse_name",
                y="is_low",
                title="Count of low-stock lines (product–warehouse)",
                template=PLOTLY_TEMPLATE,
            )
            fig.update_layout(xaxis_title="", yaxis_title="Low-stock count", height=420)
            st.plotly_chart(fig, use_container_width=True)

    # Chart: Stock status distribution
    with right:
        st.subheader("Stock Status Distribution")
        if len(df) == 0:
            st.info("No data for current filters.")
        else:
            dist = df["stock_status"].value_counts(dropna=False).reset_index()
            dist.columns = ["stock_status", "count"]
            fig = px.pie(
                dist,
                names="stock_status",
                values="count",
                hole=0.55,
                template=PLOTLY_TEMPLATE,
            )
            fig.update_layout(height=420, legend_title_text="Status")
            st.plotly_chart(fig, use_container_width=True)

    bottom_left, bottom_right = st.columns([1.1, 0.9])

    # Chart: Inventory value by category
    with bottom_left:
        st.subheader("Inventory Value by Category")
        if len(df) == 0:
            st.info("No data for current filters.")
        else:
            by_cat = df.groupby("category_name", as_index=False)["inventory_value"].sum().sort_values("inventory_value", ascending=False)
            fig = px.bar(
                by_cat.head(20),
                x="category_name",
                y="inventory_value",
                title="Top categories by inventory value",
                template=PLOTLY_TEMPLATE,
            )
            fig.update_layout(xaxis_title="", yaxis_title="Inventory value", height=420)
            fig.update_yaxes(tickprefix="$", separatethousands=True)
            st.plotly_chart(fig, use_container_width=True)

    # Table: Top risk items
    with bottom_right:
        st.subheader("Top Reorder Risk Items")
        if len(df) == 0:
            st.info("No data for current filters.")
        else:
            show_cols = [
                "product_name",
                "warehouse_name",
                "category_name",
                "quantity_on_hand",
                "reorder_point",
                "reorder_urgency",
                "reorder_risk_score",
                "supplier_name",
                "stock_status",
            ]
            t = df.copy()
            for c in ["reorder_risk_score", "reorder_urgency"]:
                if c in t.columns:
                    t[c] = pd.to_numeric(t[c], errors="coerce")
            t = t.sort_values("reorder_risk_score", ascending=False).head(15)
            st.dataframe(t[show_cols], use_container_width=True, height=420)


# -----------------------------
# Page: Reorder & Stock Health
# -----------------------------
def page_reorder_stock_health():
    st.title("🚨 Reorder & Stock Health")
    st.markdown(
        "<span class='muted'>Operational view to prioritize replenishment and reduce stockouts/overstock.</span>",
        unsafe_allow_html=True,
    )

    df = apply_inventory_filters(inv_df)
    if len(df) == 0:
        st.info("No data for current filters.")
        return

    # KPIs
    low_lines = int((df["stock_status"] == "LOW").sum())
    total_urgency = pd.to_numeric(df["reorder_urgency"], errors="coerce").sum()
    avg_staleness = pd.to_numeric(df["days_since_last_restock"], errors="coerce").mean()
    total_value = pd.to_numeric(df["inventory_value"], errors="coerce").sum()

    c1, c2, c3, c4 = st.columns([1, 1.2, 1.2, 1.2])
    with c1:
        kpi_card("Low Stock Lines", f"{low_lines:,}", "Below reorder point")
    with c2:
        kpi_card("Total Reorder Urgency", number(total_urgency), "Units needed to reach reorder point")
    with c3:
        kpi_card("Avg Days Since Restock", f"{avg_staleness:.1f}" if not pd.isna(avg_staleness) else "—", "Staleness indicator")
    with c4:
        kpi_card("Inventory Value", money(total_value), "Filtered inventory value")

    st.markdown('<div class="hr"></div>', unsafe_allow_html=True)

    left, right = st.columns([1.2, 0.8])

    # Scatter: reorder_point vs quantity_on_hand (color by status)
    with left:
        st.subheader("Stock Position vs Reorder Point")
        plot_df = df.copy()
        plot_df["quantity_on_hand"] = pd.to_numeric(plot_df["quantity_on_hand"], errors="coerce")
        plot_df["reorder_point"] = pd.to_numeric(plot_df["reorder_point"], errors="coerce")

        fig = px.scatter(
            plot_df,
            x="reorder_point",
            y="quantity_on_hand",
            color="stock_status",
            hover_data=["product_name", "warehouse_name", "supplier_name", "reorder_urgency"],
            template=PLOTLY_TEMPLATE,
            title="Each dot is a product–warehouse inventory line",
        )
        fig.update_layout(height=480, xaxis_title="Reorder Point", yaxis_title="Quantity On Hand")
        st.plotly_chart(fig, use_container_width=True)

    # Bar: Reorder urgency by product (Top N)
    with right:
        st.subheader("Top Reorder Urgency")
        topn = st.slider("Top N", 5, 30, 15, key="topn_reorder")
        g = df.copy()
        g["reorder_urgency"] = pd.to_numeric(g["reorder_urgency"], errors="coerce").fillna(0)
        by_prod = g.groupby("product_name", as_index=False)["reorder_urgency"].sum().sort_values("reorder_urgency", ascending=False).head(topn)

        fig = px.bar(
            by_prod,
            x="reorder_urgency",
            y="product_name",
            orientation="h",
            template=PLOTLY_TEMPLATE,
            title="Products needing the most urgent replenishment",
        )
        fig.update_layout(height=480, xaxis_title="Reorder urgency (units)", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown('<div class="hr"></div>', unsafe_allow_html=True)

    st.subheader("Reorder Priority List")
    st.caption("Sorted by Reorder Risk Score (highest first). Use filters in the sidebar to narrow down.")
    show_cols = [
        "product_name",
        "category_name",
        "warehouse_name",
        "quantity_on_hand",
        "reorder_point",
        "reorder_quantity",
        "days_since_last_restock",
        "restock_staleness_bucket",
        "reorder_urgency",
        "reorder_risk_score",
        "supplier_name",
        "supplier_rating",
        "stock_status",
        "inventory_value",
    ]

    t = df.copy()
    for c in ["reorder_risk_score", "inventory_value", "reorder_urgency"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.sort_values("reorder_risk_score", ascending=False)

    st.dataframe(
        t[show_cols],
        use_container_width=True,
        height=520,
    )


# -----------------------------
# Page: Purchasing & Supplier Performance (Time slicer)
# -----------------------------
def page_purchasing_supplier_performance():
    st.title("🧾 Purchasing & Supplier Performance")
    st.markdown(
        "<span class='muted'>Track purchasing efficiency, delivery delays, fill rate, and late deliveries with a time slicer.</span>",
        unsafe_allow_html=True,
    )

    df = purchase_df.copy()
    if "po_date" not in df.columns or df["po_date"].isna().all():
        st.error("purchase_mart.csv is missing a valid po_date column. Rebuild purchase_mart.")
        return

    # Page-specific sidebar controls
    st.sidebar.markdown("### 🗓 Time Slicer (Purchasing)")
    min_d = df["po_date"].min()
    max_d = df["po_date"].max()

    date_range = st.sidebar.date_input(
        "PO Date range",
        value=(min_d.date(), max_d.date()),
        min_value=min_d.date(),
        max_value=max_d.date(),
        key="po_date_range",
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    else:
        start_d, end_d = min_d, max_d

    supplier_list = ["All"] + sorted(df["supplier_name"].dropna().unique().tolist()) if "supplier_name" in df.columns else ["All"]
    po_status_list = ["All"] + sorted(df["purchase_order_status"].dropna().unique().tolist()) if "purchase_order_status" in df.columns else ["All"]
    cat_list = ["All"] + sorted(df["category_name"].dropna().unique().tolist()) if "category_name" in df.columns else ["All"]

    sel_sup = st.sidebar.selectbox("Supplier (Purchasing)", supplier_list, index=0, key="po_supplier")
    sel_po_status = st.sidebar.selectbox("PO Status", po_status_list, index=0, key="po_status")
    sel_po_cat = st.sidebar.selectbox("Category (Purchasing)", cat_list, index=0, key="po_cat")

    # Apply filters
    f = df[(df["po_date"] >= start_d) & (df["po_date"] <= end_d)].copy()
    if sel_sup != "All" and "supplier_name" in f.columns:
        f = f[f["supplier_name"] == sel_sup]
    if sel_po_status != "All" and "purchase_order_status" in f.columns:
        f = f[f["purchase_order_status"] == sel_po_status]
    if sel_po_cat != "All" and "category_name" in f.columns:
        f = f[f["category_name"] == sel_po_cat]

    if len(f) == 0:
        st.info("No purchasing rows for selected filters.")
        return

    # KPIs
    qty_ordered = pd.to_numeric(f["quantity_ordered"], errors="coerce").sum()
    qty_received = pd.to_numeric(f["quantity_received"], errors="coerce").sum()
    fill_rate = safe_div(qty_received, qty_ordered)
    late_rate = pd.to_numeric(f.get("is_late", pd.Series(dtype=float)), errors="coerce").mean()
    avg_delay = pd.to_numeric(f.get("time_delay_days", pd.Series(dtype=float)), errors="coerce").mean()
    avg_lead = pd.to_numeric(f.get("lead_time_days", pd.Series(dtype=float)), errors="coerce").mean()

    c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1, 1, 1])
    with c1:
        kpi_card("Total PO Qty Ordered", number(qty_ordered), "Sum(quantity_ordered)")
    with c2:
        kpi_card("Total PO Qty Received", number(qty_received), "Sum(quantity_received)")
    with c3:
        kpi_card("Fill Rate", pct(fill_rate) if not pd.isna(fill_rate) else "—", "Received / Ordered")
    with c4:
        kpi_card("Late PO %", pct(late_rate) if not pd.isna(late_rate) else "—", "Share of late lines")
    with c5:
        kpi_card("Avg Delay (days)", f"{avg_delay:.2f}" if not pd.isna(avg_delay) else "—", "Actual - expected")

    st.markdown('<div class="hr"></div>', unsafe_allow_html=True)

    left, right = st.columns([1.1, 0.9])

    # Trend: Fill rate over time (weekly)
    with left:
        st.subheader("Fill Rate Trend (Weekly)")
        g = f.copy()
        g["week"] = g["po_date"].dt.to_period("W").dt.start_time
        g["q_ord"] = pd.to_numeric(g["quantity_ordered"], errors="coerce")
        g["q_rec"] = pd.to_numeric(g["quantity_received"], errors="coerce")
        weekly = g.groupby("week", as_index=False).agg(q_ord=("q_ord", "sum"), q_rec=("q_rec", "sum"))
        weekly["fill_rate"] = weekly.apply(lambda r: safe_div(r["q_rec"], r["q_ord"]), axis=1)

        fig = px.line(
            weekly,
            x="week",
            y="fill_rate",
            markers=True,
            template=PLOTLY_TEMPLATE,
            title="Weekly Fill Rate",
        )
        fig.update_layout(height=420, xaxis_title="", yaxis_title="Fill rate")
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    # Supplier comparison
    with right:
        st.subheader("Late % by Supplier (Top)")
        g = f.copy()
        if "supplier_name" in g.columns and "is_late" in g.columns:
            g["is_late"] = pd.to_numeric(g["is_late"], errors="coerce")
            by_sup = g.groupby("supplier_name", as_index=False)["is_late"].mean().sort_values("is_late", ascending=False).head(12)

            fig = px.bar(
                by_sup,
                x="supplier_name",
                y="is_late",
                template=PLOTLY_TEMPLATE,
                title="Higher = worse",
            )
            fig.update_layout(height=420, xaxis_title="", yaxis_title="Late %")
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Supplier late % chart needs supplier_name and is_late columns.")

    bottom_left, bottom_right = st.columns([1.1, 0.9])

    with bottom_left:
        st.subheader("Avg Delay by Supplier (Top)")
        g = f.copy()
        g["time_delay_days"] = pd.to_numeric(g.get("time_delay_days", pd.Series(dtype=float)), errors="coerce")
        by_sup = g.groupby("supplier_name", as_index=False)["time_delay_days"].mean().sort_values("time_delay_days", ascending=False).head(12)

        fig = px.bar(
            by_sup,
            x="supplier_name",
            y="time_delay_days",
            template=PLOTLY_TEMPLATE,
            title="Average delay in days (actual - expected)",
        )
        fig.update_layout(height=420, xaxis_title="", yaxis_title="Avg delay (days)")
        st.plotly_chart(fig, use_container_width=True)

    with bottom_right:
        st.subheader("Worst Delayed Lines (Evidence)")
        cols = [
            "purchase_order_id",
            "purchase_order_item_id",
            "supplier_name",
            "product_name",
            "po_date",
            "expected_delivery_date",
            "actual_delivery_date",
            "time_delay_days",
            "quantity_ordered",
            "quantity_received",
            "fill_rate",
            "purchase_order_status",
        ]
        t = f.copy()
        t["time_delay_days"] = pd.to_numeric(t["time_delay_days"], errors="coerce")
        t = t.sort_values("time_delay_days", ascending=False).head(20)
        st.dataframe(t[cols], use_container_width=True, height=420)


# -----------------------------
# Page: Sales & Demand Trends (Time slicer)
# -----------------------------
def page_sales_demand_trends():
    st.title("📈 Sales & Demand Trends")
    st.markdown(
        "<span class='muted'>Understand demand patterns, top categories/products, and operational shipping performance.</span>",
        unsafe_allow_html=True,
    )

    df = order_df.copy()
    if "order_date" not in df.columns or df["order_date"].isna().all():
        st.error("order_mart.csv is missing a valid order_date column. Rebuild order_mart.")
        return

    st.sidebar.markdown("### 🗓 Time Slicer (Sales)")
    min_d = df["order_date"].min()
    max_d = df["order_date"].max()

    date_range = st.sidebar.date_input(
        "Order date range",
        value=(min_d.date(), max_d.date()),
        min_value=min_d.date(),
        max_value=max_d.date(),
        key="order_date_range",
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    else:
        start_d, end_d = min_d, max_d

    cat_list = ["All"] + sorted(df["category_name"].dropna().unique().tolist()) if "category_name" in df.columns else ["All"]
    label_list = ["All"] + sorted(df["label"].dropna().unique().tolist()) if "label" in df.columns else ["All"]
    market_list = ["All"] + sorted(df["market"].dropna().unique().tolist()) if "market" in df.columns else ["All"]
    status_list = ["All"] + sorted(df["order_status"].dropna().unique().tolist()) if "order_status" in df.columns else ["All"]

    sel_cat2 = st.sidebar.selectbox("Category (Sales)", cat_list, index=0, key="sales_cat")
    sel_label2 = st.sidebar.selectbox("Label (Sales)", label_list, index=0, key="sales_label")
    sel_market = st.sidebar.selectbox("Market", market_list, index=0, key="sales_market")
    sel_status = st.sidebar.selectbox("Order Status", status_list, index=0, key="sales_status")

    f = df[(df["order_date"] >= start_d) & (df["order_date"] <= end_d)].copy()
    if sel_cat2 != "All":
        f = f[f["category_name"] == sel_cat2]
    if sel_label2 != "All":
        f = f[f["label"] == sel_label2]
    if sel_market != "All":
        f = f[f["market"] == sel_market]
    if sel_status != "All":
        f = f[f["order_status"] == sel_status]

    if len(f) == 0:
        st.info("No sales rows for selected filters.")
        return

    # KPIs
    sales_amt = pd.to_numeric(f["sales_amount"], errors="coerce").sum()
    qty_sold = pd.to_numeric(f["order_qty"], errors="coerce").sum()
    avg_disc = pd.to_numeric(f.get("discount_rate", pd.Series(dtype=float)), errors="coerce").mean()
    avg_ship = pd.to_numeric(f.get("shipping_days", pd.Series(dtype=float)), errors="coerce").mean()

    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1, 1])
    with c1:
        kpi_card("Total Sales Amount", money(sales_amt), "Sum(sales_amount)")
    with c2:
        kpi_card("Total Quantity Sold", number(qty_sold), "Sum(order_qty)")
    with c3:
        kpi_card("Avg Discount Rate", pct(avg_disc / 100.0) if (not pd.isna(avg_disc) and avg_disc > 1) else (pct(avg_disc) if not pd.isna(avg_disc) else "—"),
                 "Depends on source scale")
    with c4:
        kpi_card("Avg Shipping Days", f"{avg_ship:.2f}" if not pd.isna(avg_ship) else "—", "Ship date - order date")

    st.markdown('<div class="hr"></div>', unsafe_allow_html=True)

    left, right = st.columns([1.1, 0.9])

    # Sales trend (weekly)
    with left:
        st.subheader("Sales Trend (Weekly)")
        g = f.copy()
        g["week"] = g["order_date"].dt.to_period("W").dt.start_time
        g["sales_amount"] = pd.to_numeric(g["sales_amount"], errors="coerce")
        weekly = g.groupby("week", as_index=False)["sales_amount"].sum()

        fig = px.line(
            weekly,
            x="week",
            y="sales_amount",
            markers=True,
            template=PLOTLY_TEMPLATE,
            title="Weekly sales amount",
        )
        fig.update_layout(height=420, xaxis_title="", yaxis_title="Sales amount")
        fig.update_yaxes(tickprefix="$", separatethousands=True)
        st.plotly_chart(fig, use_container_width=True)

    # Top categories by sales
    with right:
        st.subheader("Top Categories by Sales")
        by_cat = f.groupby("category_name", as_index=False)["sales_amount"].sum().sort_values("sales_amount", ascending=False).head(12)
        fig = px.bar(
            by_cat,
            x="category_name",
            y="sales_amount",
            template=PLOTLY_TEMPLATE,
            title="Top categories (filtered)",
        )
        fig.update_layout(height=420, xaxis_title="", yaxis_title="Sales amount")
        fig.update_yaxes(tickprefix="$", separatethousands=True)
        st.plotly_chart(fig, use_container_width=True)

    bottom_left, bottom_right = st.columns([1.1, 0.9])

    with bottom_left:
        st.subheader("Top Products by Quantity Sold")
        topn = st.slider("Top N products", 5, 30, 15, key="topn_products_sales")
        by_prod = f.groupby("product_name", as_index=False)["order_qty"].sum().sort_values("order_qty", ascending=False).head(topn)

        fig = px.bar(
            by_prod,
            x="order_qty",
            y="product_name",
            orientation="h",
            template=PLOTLY_TEMPLATE,
            title="Products with highest demand (qty)",
        )
        fig.update_layout(height=420, xaxis_title="Quantity sold", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

    with bottom_right:
        st.subheader("Operational Table (Evidence)")
        cols = [
            "order_id",
            "order_item_id",
            "order_date",
            "ship_date",
            "shipping_days",
            "order_status",
            "shipping_mode",
            "product_name",
            "category_name",
            "customer_segment",
            "market",
            "order_qty",
            "sales_amount",
            "discount_rate",
        ]
        t = f.copy()
        t["sales_amount"] = pd.to_numeric(t["sales_amount"], errors="coerce")
        t = t.sort_values("sales_amount", ascending=False).head(25)
        st.dataframe(t[cols], use_container_width=True, height=420)


# -----------------------------
# Main router
# -----------------------------
if page == "Executive Overview":
    page_executive_overview()
elif page == "Reorder & Stock Health":
    page_reorder_stock_health()
elif page == "Purchasing & Supplier Performance":
    page_purchasing_supplier_performance()
elif page == "Sales & Demand Trends":
    page_sales_demand_trends()

st.sidebar.markdown('<div class="hr"></div>', unsafe_allow_html=True)
st.sidebar.markdown("### ✅ Data Sources")
st.sidebar.markdown(f"- Inventory mart: `{INV_MART_PATH.relative_to(PROJECT_ROOT)}`")
st.sidebar.markdown(f"- Purchase mart: `{PURCHASE_MART_PATH.relative_to(PROJECT_ROOT)}`")
st.sidebar.markdown(f"- Order mart: `{ORDER_MART_PATH.relative_to(PROJECT_ROOT)}`")

st.sidebar.markdown('<div class="hr"></div>', unsafe_allow_html=True)
st.sidebar.caption("Tip: Rerun your pipeline scripts to refresh CSVs, then reload the page (or enable auto-refresh).")
