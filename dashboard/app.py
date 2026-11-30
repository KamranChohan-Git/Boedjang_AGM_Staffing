
import sys
import math
from pathlib import Path
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import streamlit as st

# Add project root to Python path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from config import RAW_DATA_PATH, DEFAULT_SCR_THRESHOLD
from src.pipeline import run_pipeline
from src.recommendation_engine import generate_staff_cost_recommendations


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="Boedjang Staff Cost Dashboard",
    page_icon="📊",
    layout="wide"
)

st.title("Boedjang Group - Staff Cost Dashboard")
st.caption(
    "Financial overview based on estimated monthly staff cost "
    "and historical revenue."
)


# --------------------------------------------------
# LOAD PIPELINE DATA
# --------------------------------------------------

@st.cache_data
def load_pipeline_data(file_path, file_modified):
    return run_pipeline(
        file_path=file_path,
        threshold=DEFAULT_SCR_THRESHOLD
    )


pipeline_results = load_pipeline_data(
    str(RAW_DATA_PATH),
    RAW_DATA_PATH.stat().st_mtime
)

financial_data = pipeline_results["financial_data"]

monthly_revenue = financial_data["monthly_revenue"].copy()
monthly_staff_cost = financial_data["monthly_staff_cost"].copy()

# Convert Period values to strings for filtering
monthly_revenue["month_label"] = monthly_revenue["month"].astype(str)


# --------------------------------------------------
# SIDEBAR FILTERS
# --------------------------------------------------

st.sidebar.header("Dashboard Filters")

available_outlets = sorted(
    monthly_staff_cost["outlet_id"].unique().tolist()
)

selected_outlets = st.sidebar.multiselect(
    "Select Outlet(s)",
    options=available_outlets,
    default=available_outlets
)

available_months = sorted(
    monthly_revenue["month_label"].unique().tolist()
)

selected_months = st.sidebar.multiselect(
    "Select Month(s)",
    options=["All Months"] + available_months,
    default=["All Months"]
)

threshold = st.sidebar.number_input(
    "SCR Threshold (%)",
    min_value=0.0,
    max_value=100.0,
    value=float(DEFAULT_SCR_THRESHOLD),
    step=1.0
)

st.sidebar.caption(
    "Select All Months to include all available revenue months."
)


# --------------------------------------------------
# VALIDATE FILTERS
# --------------------------------------------------

if not selected_outlets:
    st.warning("Please select at least one outlet.")
    st.stop()

if not selected_months:
    st.warning("Please select All Months or at least one month.")
    st.stop()


# --------------------------------------------------
# FILTER MONTHLY REVENUE
# --------------------------------------------------

filtered_revenue = monthly_revenue[
    monthly_revenue["outlet_id"].isin(selected_outlets)
].copy()

# If All Months is selected, include every available month
if "All Months" not in selected_months:
    filtered_revenue = filtered_revenue[
        filtered_revenue["month_label"].isin(selected_months)
    ]


# Calculate revenue summary for the selected period
revenue_summary = (
    filtered_revenue
    .groupby("outlet_id")
    .agg(
        total_revenue=("monthly_revenue", "sum"),
        avg_monthly_revenue=("monthly_revenue", "mean"),
        active_months=("month", "nunique")
    )
    .reset_index()
)


# --------------------------------------------------
# COMBINE REVENUE AND STAFF COST
# --------------------------------------------------

filtered_staff_cost = monthly_staff_cost[
    monthly_staff_cost["outlet_id"].isin(selected_outlets)
].copy()

dashboard_data = pd.merge(
    filtered_staff_cost,
    revenue_summary,
    on="outlet_id",
    how="left",
    validate="one_to_one"
)

# No revenue record means no observed revenue for the selected period.
# Keep average revenue as NaN rather than treating it as zero.
dashboard_data["total_revenue"] = (
    dashboard_data["total_revenue"].fillna(0)
)

dashboard_data["active_months"] = (
    dashboard_data["active_months"].fillna(0).astype(int)
)

# Recalculate SCR using selected-period average monthly revenue
dashboard_data["staff_cost_ratio"] = (
    dashboard_data["monthly_staff_cost"]
    / dashboard_data["avg_monthly_revenue"].where(
        dashboard_data["avg_monthly_revenue"] > 0
    )
) * 100


# --------------------------------------------------
# STAFF COST ADJUSTMENT
# --------------------------------------------------

dashboard_data["target_staff_cost"] = (
    dashboard_data["avg_monthly_revenue"] * threshold / 100
)

# Positive adjustment = room to add staff cost
# Negative adjustment = staff cost reduction needed
dashboard_data["cost_adjustment"] = (
    dashboard_data["target_staff_cost"]
    - dashboard_data["monthly_staff_cost"]
)

dashboard_data["average_staff_cost_per_employee"] = (
    dashboard_data["monthly_staff_cost"]
    / dashboard_data["total_employees"].replace(0, float("nan"))
)


def describe_employee_equivalent(row):
    adjustment = row["cost_adjustment"]
    average_employee_cost = row["average_staff_cost_per_employee"]

    if pd.isna(adjustment):
        return "Insufficient revenue data"

    if adjustment == 0:
        return "No adjustment needed"

    # If the adjustment is smaller than one employee's average cost,
    # show the monetary adjustment only.
    if (
        pd.isna(average_employee_cost)
        or average_employee_cost <= 0
        or abs(adjustment) < average_employee_cost
    ):
        return "Cost adjustment only"

    employee_equivalent = math.floor(
        abs(adjustment) / average_employee_cost
    )

    if adjustment < 0:
        return f"Approx. {employee_equivalent} employee-equivalent(s) to reduce"

    return f"Room for approx. {employee_equivalent} employee-equivalent(s)"


dashboard_data["employee_equivalent_note"] = dashboard_data.apply(
    describe_employee_equivalent,
    axis=1
)


# --------------------------------------------------
# DYNAMIC RECOMMENDATIONS
# --------------------------------------------------

recommendations = generate_staff_cost_recommendations(
    dashboard_data,
    threshold=threshold
)

dashboard_data["financial_status"] = recommendations["financial_status"]
dashboard_data["recommendation"] = recommendations["recommendation"]


# --------------------------------------------------
# KPI SECTION
# --------------------------------------------------

st.header("Financial Overview")

total_revenue = dashboard_data["total_revenue"].sum()

total_monthly_staff_cost = (
    dashboard_data["monthly_staff_cost"].sum()
)

average_outlet_scr = dashboard_data["staff_cost_ratio"].mean()

outlets_above_threshold = (
    dashboard_data["financial_status"] == "Above Threshold"
).sum()

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Revenue",
    f"Rp {total_revenue:,.0f}"
)

col2.metric(
    "Estimated Monthly Staff Cost",
    f"Rp {total_monthly_staff_cost:,.0f}"
)

col3.metric(
    "Average Outlet SCR",
    (
        f"{average_outlet_scr:.2f}%"
        if pd.notna(average_outlet_scr)
        else "N/A"
    )
)

col4.metric(
    "Outlets Above Threshold",
    f"{outlets_above_threshold} / {len(dashboard_data)}"
)

st.caption(
    "Staff cost represents the current employee roster cost. "
    "It is an estimate applied to the selected historical revenue period, "
    "not actual historical payroll."
)


# --------------------------------------------------
# REVENUE AND STAFF COST CHARTS
# --------------------------------------------------

st.header("Revenue and Staff Cost by Outlet")

chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("Average Monthly Revenue by Outlet")
    st.caption("Unit: Indonesian Rupiah (IDR)")

    revenue_chart = (
        dashboard_data
        .dropna(subset=["avg_monthly_revenue"])
        .sort_values("avg_monthly_revenue", ascending=False)
        .set_index("outlet_id")[["avg_monthly_revenue"]]
    )

    if not revenue_chart.empty:
        st.bar_chart(revenue_chart)
    else:
        st.info("No revenue data available for the selected filters.")


with chart_col2:
    st.subheader("Estimated Monthly Staff Cost by Outlet")
    st.caption("Unit: Indonesian Rupiah (IDR)")

    staff_cost_chart = (
        dashboard_data
        .sort_values("monthly_staff_cost", ascending=False)
        .set_index("outlet_id")[["monthly_staff_cost"]]
    )

    st.bar_chart(staff_cost_chart)


# --------------------------------------------------
# STAFF COST ADJUSTMENT TABLE
# --------------------------------------------------

st.header("Staff Cost Adjustment Analysis")

st.write(
    "This section estimates the financial adjustment needed "
    "for each outlet to meet the selected SCR threshold."
)

adjustment_columns = [
    "outlet_id",
    "avg_monthly_revenue",
    "monthly_staff_cost",
    "target_staff_cost",
    "cost_adjustment",
    "average_staff_cost_per_employee",
    "employee_equivalent_note"
]

adjustment_table = dashboard_data[adjustment_columns].copy()

adjustment_table = adjustment_table.rename(
    columns={
        "outlet_id": "Outlet",
        "avg_monthly_revenue": "Average Monthly Revenue",
        "monthly_staff_cost": "Current Monthly Staff Cost",
        "target_staff_cost": "Target Staff Cost",
        "cost_adjustment": "Cost Adjustment",
        "average_staff_cost_per_employee": "Average Cost per Employee",
        "employee_equivalent_note": "Employee Equivalent"
    }
)

st.dataframe(
    adjustment_table,
    hide_index=True,
    use_container_width=True,
    column_config={
        "Average Monthly Revenue": st.column_config.NumberColumn(
            format="Rp %.0f"
        ),
        "Current Monthly Staff Cost": st.column_config.NumberColumn(
            format="Rp %.0f"
        ),
        "Target Staff Cost": st.column_config.NumberColumn(
            format="Rp %.0f"
        ),
        "Cost Adjustment": st.column_config.NumberColumn(
            format="Rp %.0f"
        ),
        "Average Cost per Employee": st.column_config.NumberColumn(
            format="Rp %.0f"
        )
    }
)

st.caption(
    "A negative cost adjustment indicates the estimated cost reduction "
    "needed. A positive value indicates financial room for additional "
    "staff cost. Employee-equivalent values are cost estimates, "
    "not direct hiring or termination instructions."
)

# =========================================================
# MONTHLY TREND ANALYSIS
# =========================================================

st.divider()
st.header("Monthly Trend Analysis")

# Get monthly financial data
monthly_trend = financial_data["financial_analysis"].copy()

# Apply outlet filter
monthly_trend = monthly_trend[
    monthly_trend["outlet_id"].isin(selected_outlets)
].copy()

# Apply month filter
if selected_months and "All Months" not in selected_months:
    monthly_trend = monthly_trend[
        monthly_trend["month"].astype(str).isin(selected_months)
    ].copy()

# Prepare month label
monthly_trend["month_label"] = monthly_trend["month"].astype(str)

# Sort chronologically
monthly_trend = monthly_trend.sort_values("month")


# ---------------------------------------------------------
# A. MONTHLY REVENUE TREND
# ---------------------------------------------------------

st.subheader("Monthly Revenue Trend")

if not monthly_trend.empty:

    fig_revenue = px.line(
        monthly_trend,
        x="month_label",
        y="monthly_revenue",
        color=monthly_trend["outlet_id"].astype(str),
        markers=True,
        labels={
            "month_label": "Month",
            "monthly_revenue": "Monthly Revenue (IDR)",
            "color": "Outlet"
        }
    )

    fig_revenue.update_traces(
        line=dict(width=2.5),
        marker=dict(size=7),
        hovertemplate=(
            "Month: %{x}<br>"
            "Revenue: Rp%{y:,.0f}"
            "<extra></extra>"
        )
    )

    fig_revenue.update_layout(
        template="plotly_white",
        height=400,
        margin=dict(l=20, r=20, t=20, b=20),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0
        ),
        xaxis_title="Month",
        yaxis_title="Revenue (IDR)",
        yaxis=dict(tickformat=",.0f"),
    )

    st.plotly_chart(
        fig_revenue,
        use_container_width=True
    )

else:
    st.info("No monthly revenue data available.")


# ---------------------------------------------------------
# B. MONTHLY SCR TREND
# ---------------------------------------------------------

st.subheader("Monthly Staff Cost Ratio Trend")

if not monthly_trend.empty:

    fig_scr = px.line(
        monthly_trend,
        x="month_label",
        y="staff_cost_ratio",
        color=monthly_trend["outlet_id"].astype(str),
        markers=True,
        labels={
            "month_label": "Month",
            "staff_cost_ratio": "Staff Cost Ratio (%)",
            "color": "Outlet"
        }
    )

    # Add selected SCR threshold
    fig_scr.add_hline(
        y=threshold,
        line_dash="dash",
        line_color="red",
        annotation_text=f"Threshold: {threshold:.2f}%",
        annotation_position="top right"
    )

    fig_scr.update_traces(
        line=dict(width=2.5),
        marker=dict(size=7),
        hovertemplate=(
            "Month: %{x}<br>"
            "SCR: %{y:.2f}%"
            "<extra></extra>"
        )
    )

    fig_scr.update_layout(
        template="plotly_white",
        height=400,
        margin=dict(l=20, r=20, t=20, b=20),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0
        ),
        xaxis_title="Month",
        yaxis_title="Staff Cost Ratio (%)",
        yaxis=dict(ticksuffix="%")
    )

    st.plotly_chart(
        fig_scr,
        use_container_width=True
    )

else:
    st.info("No monthly SCR data available.")

# =========================================================
# MONTHLY DETAIL TABLE WITH PAGINATION
# =========================================================

st.divider()
st.header("Monthly Financial Details")

st.caption(
    "Detailed monthly revenue, estimated staff cost, "
    "and staff cost ratio for each outlet."
)

# Prepare monthly detail data
monthly_detail = monthly_trend[
    [
        "outlet_id",
        "month_label",
        "monthly_revenue",
        "monthly_staff_cost",
        "staff_cost_ratio"
    ]
].copy()

monthly_detail = monthly_detail.rename(
    columns={
        "outlet_id": "Outlet",
        "month_label": "Month",
        "monthly_revenue": "Monthly Revenue",
        "monthly_staff_cost": "Estimated Monthly Staff Cost",
        "staff_cost_ratio": "SCR"
    }
)

# Sort by month and outlet
monthly_detail = monthly_detail.sort_values(
    ["Month", "Outlet"]
).reset_index(drop=True)


if monthly_detail.empty:

    st.info("No monthly records available.")

else:

    # Pagination settings
    records_per_page = 10
    total_records = len(monthly_detail)

    total_pages = math.ceil(
        total_records / records_per_page
    )

    # Initialize page state
    if "monthly_detail_page" not in st.session_state:
        st.session_state.monthly_detail_page = 0

    # Keep page number valid after filter changes
    st.session_state.monthly_detail_page = min(
        st.session_state.monthly_detail_page,
        total_pages - 1
    )

    current_page = st.session_state.monthly_detail_page

    start_index = current_page * records_per_page
    end_index = min(
        start_index + records_per_page,
        total_records
    )

    # Get current page
    page_data = monthly_detail.iloc[
        start_index:end_index
    ].copy()

    # Format numeric values
    page_data["Monthly Revenue"] = (
        page_data["Monthly Revenue"].apply(
            lambda x: f"Rp{x:,.0f}" if pd.notna(x) else "N/A"
        )
    )

    page_data["Estimated Monthly Staff Cost"] = (
        page_data["Estimated Monthly Staff Cost"].apply(
            lambda x: f"Rp{x:,.0f}" if pd.notna(x) else "N/A"
        )
    )

    page_data["SCR"] = (
        page_data["SCR"].apply(
            lambda x: f"{x:,.2f}%" if pd.notna(x) else "N/A"
        )
    )

    # Table information
    st.caption(
        f"Showing {start_index + 1:,}–{end_index:,} "
        f"of {total_records:,} records"
    )

    st.dataframe(
        page_data,
        use_container_width=True,
        hide_index=True
    )

    # Pagination buttons
    def previous_month_page():
        st.session_state.monthly_detail_page = max(
            0,
            st.session_state.monthly_detail_page - 1
        )

    def next_month_page():
        st.session_state.monthly_detail_page = min(
            total_pages - 1,
            st.session_state.monthly_detail_page + 1
        )

    col_prev, col_page, col_next = st.columns(
        [1, 2, 1]
    )

    with col_prev:
        st.button(
            "← Previous",
            on_click=previous_month_page,
            disabled=(current_page == 0),
            use_container_width=True,
            key="monthly_previous"
        )

    with col_page:
        st.markdown(
            f"<div style='text-align:center; padding:8px;'>"
            f"Page {current_page + 1:,} of {total_pages:,}"
            f"</div>",
            unsafe_allow_html=True
        )

    with col_next:
        st.button(
            "Next →",
            on_click=next_month_page,
            disabled=(current_page == total_pages - 1),
            use_container_width=True,
            key="monthly_next"
        )

# --------------------------------------------------
# RECOMMENDATIONS TABLE
# --------------------------------------------------

st.header("Outlet Recommendations")

recommendation_columns = [
    "outlet_id",
    "staff_cost_ratio",
    "financial_status",
    "recommendation"
]

recommendation_table = dashboard_data[
    recommendation_columns
].rename(
    columns={
        "outlet_id": "Outlet",
        "staff_cost_ratio": "SCR (%)",
        "financial_status": "Financial Status",
        "recommendation": "Recommendation"
    }
)

st.dataframe(
    recommendation_table,
    hide_index=True,
    use_container_width=True,
    column_config={
        "SCR (%)": st.column_config.NumberColumn(
            format="%.2f%%"
        )
    }
)
