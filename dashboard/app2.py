
import sys
import math
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

# =========================================================
# 1. PROJECT CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from config import RAW_DATA_PATH, DEFAULT_SCR_THRESHOLD
from src.pipeline import run_pipeline


st.set_page_config(
    page_title="Boedjang Group - Staff Cost Dashboard",
    page_icon="📊",
    layout="wide"
)


# =========================================================
# 2. HELPER FUNCTIONS
# =========================================================

def format_idr(value):
    """Format Rupiah using international thousands separators."""
    if pd.isna(value):
        return "N/A"

    return f"Rp{value:,.0f}"


def format_number(value, decimals=2):
    """Format numbers using comma thousands separators."""
    if pd.isna(value):
        return "N/A"

    return f"{value:,.{decimals}f}"


def format_percentage(value):
    if pd.isna(value):
        return "N/A"

    return f"{value:,.2f}%"


def format_signed_idr(value):
    """Show positive and negative cost adjustments clearly."""
    if pd.isna(value):
        return "N/A"

    if value > 0:
        return f"+{format_idr(value)}"

    if value < 0:
        return f"-{format_idr(abs(value))}"

    return format_idr(0)


def previous_page():
    st.session_state["monthly_page"] = max(
        0, st.session_state["monthly_page"] - 1
    )


def next_page():
    st.session_state["monthly_page"] += 1


# =========================================================
# 3. LOAD PIPELINE DATA
# =========================================================

@st.cache_data
def load_pipeline_data(file_path, file_modified_time):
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
financial_analysis = financial_data["financial_analysis"].copy()


# Convert month into string for dashboard filtering and display
monthly_revenue["month_label"] = monthly_revenue["month"].astype(str)
financial_analysis["month_label"] = financial_analysis["month"].astype(str)


# =========================================================
# 4. DASHBOARD TITLE
# =========================================================

st.title("Boedjang Group - Staff Cost Dashboard")

st.caption(
    "Financial overview and staff cost analysis across selected outlets "
    "and months."
)


# =========================================================
# 5. SIDEBAR FILTERS
# =========================================================

st.sidebar.header("Dashboard Filters")

available_outlets = sorted(
    monthly_staff_cost["outlet_id"].dropna().unique().tolist()
)

selected_outlets = st.sidebar.multiselect(
    "Select Outlet(s)",
    options=available_outlets,
    default=available_outlets
)

available_months = sorted(
    monthly_revenue["month_label"].dropna().unique().tolist()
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

if not selected_outlets:
    st.warning("Please select at least one outlet.")
    st.stop()


# All Months takes priority if selected
if not selected_months or "All Months" in selected_months:
    months_to_include = available_months
else:
    months_to_include = selected_months


# =========================================================
# 6. FILTER DATA
# =========================================================

filtered_monthly_revenue = monthly_revenue[
    (monthly_revenue["outlet_id"].isin(selected_outlets))
    & (monthly_revenue["month_label"].isin(months_to_include))
].copy()

filtered_monthly_staff_cost = monthly_staff_cost[
    monthly_staff_cost["outlet_id"].isin(selected_outlets)
].copy()

filtered_monthly_analysis = financial_analysis[
    (financial_analysis["outlet_id"].isin(selected_outlets))
    & (financial_analysis["month_label"].isin(months_to_include))
].copy()


# =========================================================
# 7. CALCULATE SELECTED-PERIOD REVENUE
# =========================================================

revenue_summary = (
    filtered_monthly_revenue
    .groupby("outlet_id")
    .agg(
        total_revenue=("monthly_revenue", "sum"),
        avg_monthly_revenue=("monthly_revenue", "mean"),
        active_months=("month_label", "nunique")
    )
    .reset_index()
)


# Combine revenue with current employee cost
summary = pd.merge(
    filtered_monthly_staff_cost,
    revenue_summary,
    on="outlet_id",
    how="left",
    validate="one_to_one"
)

# No observed revenue rows are different from zero revenue.
# Keep average revenue missing when no revenue records exist.
summary["total_revenue"] = summary["total_revenue"].fillna(0)
summary["active_months"] = (
    summary["active_months"].fillna(0).astype(int)
)

# Calculate SCR using average monthly revenue
summary["staff_cost_ratio"] = (
    summary["monthly_staff_cost"]
    / summary["avg_monthly_revenue"].where(
        summary["avg_monthly_revenue"] > 0
    )
) * 100


# =========================================================
# 8. CALCULATE COST ADJUSTMENT
# =========================================================

summary["target_staff_cost"] = (
    summary["avg_monthly_revenue"] * threshold / 100
)

summary["cost_adjustment"] = (
    summary["target_staff_cost"] - summary["monthly_staff_cost"]
)

# Average estimated monthly cost per employee
summary["avg_staff_cost_per_employee"] = (
    summary["monthly_staff_cost"]
    / summary["total_employees"].replace(0, float("nan"))
)

# Employee equivalent is only meaningful when average employee cost exists
summary["employee_equivalent"] = summary.apply(
    lambda row: (
        math.floor(
            abs(row["cost_adjustment"])
            / row["avg_staff_cost_per_employee"]
        )
        if (
            pd.notna(row["cost_adjustment"])
            and pd.notna(row["avg_staff_cost_per_employee"])
            and row["avg_staff_cost_per_employee"] > 0
            and abs(row["cost_adjustment"])
                >= row["avg_staff_cost_per_employee"]
        )
        else None
    ),
    axis=1
)


def describe_adjustment(row):
    adjustment = row["cost_adjustment"]
    avg_employee_cost = row["avg_staff_cost_per_employee"]
    employee_equivalent = row["employee_equivalent"]

    if pd.isna(adjustment):
        return "Insufficient revenue data"

    if adjustment == 0:
        return "No adjustment needed"

    if pd.isna(avg_employee_cost) or avg_employee_cost <= 0:
        return "Cost adjustment only; employee cost unavailable"

    if abs(adjustment) < avg_employee_cost:
        if adjustment < 0:
            return "Cost reduction amount only (< 1 employee equivalent)"

        return "Additional cost capacity only (< 1 employee equivalent)"

    if adjustment < 0:
        return f"Approximately {int(employee_equivalent)} employee-equivalent(s) to reduce"

    return f"Approximately {int(employee_equivalent)} employee-equivalent(s) of additional cost capacity"


summary["adjustment_interpretation"] = summary.apply(
    describe_adjustment,
    axis=1
)


# =========================================================
# 9. FINANCIAL STATUS AND RECOMMENDATIONS
# =========================================================

summary["financial_status"] = "Within Threshold"

summary.loc[
    summary["staff_cost_ratio"] > threshold,
    "financial_status"
] = "Above Threshold"

summary.loc[
    summary["staff_cost_ratio"].isna(),
    "financial_status"
] = "Insufficient Financial Data"

recommendation_mapping = {
    "Within Threshold": "Maintain Current Staff Cost",
    "Above Threshold": "Review Staff Cost",
    "Insufficient Financial Data": "Review Financial Data"
}

summary["recommendation"] = (
    summary["financial_status"].map(recommendation_mapping)
)


# =========================================================
# 10. KPI SUMMARY
# =========================================================

st.header("Financial Overview")

total_revenue = filtered_monthly_revenue["monthly_revenue"].sum()

total_monthly_staff_cost = summary["monthly_staff_cost"].sum()

average_outlet_scr = summary["staff_cost_ratio"].mean()

outlets_above_threshold = (
    summary["financial_status"] == "Above Threshold"
).sum()

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Revenue (Selected Period)",
    format_idr(total_revenue)
)

col2.metric(
    "Estimated Monthly Staff Cost",
    format_idr(total_monthly_staff_cost)
)

col3.metric(
    "Average Outlet SCR",
    format_percentage(average_outlet_scr)
)

col4.metric(
    "Outlets Above Threshold",
    f"{outlets_above_threshold} / {len(summary)}"
)

st.caption(
    "Average Outlet SCR is the simple average of outlet-level SCRs. "
    "Estimated Monthly Staff Cost uses the current employee information."
)


# =========================================================
# 11. REVENUE AND STAFF COST CHARTS
# =========================================================

st.divider()
st.header("Outlet Financial Comparison")

chart_col1, chart_col2 = st.columns(2)

# Average monthly revenue
with chart_col1:
    st.subheader("Average Monthly Revenue by Outlet")

    revenue_chart_data = (
        summary.dropna(subset=["avg_monthly_revenue"])
        .sort_values("avg_monthly_revenue", ascending=False)
        .copy()
    )

    if not revenue_chart_data.empty:
        fig_revenue = px.bar(
            revenue_chart_data,
            x="outlet_id",
            y="avg_monthly_revenue",
            labels={
                "outlet_id": "Outlet",
                "avg_monthly_revenue": "Average Monthly Revenue (IDR)"
            },
            text="avg_monthly_revenue"
        )

        fig_revenue.update_traces(
            texttemplate="%{y:,.0f}",
            textposition="outside",
            hovertemplate=(
                "Outlet: %{x}<br>"
                "Average Monthly Revenue: Rp%{y:,.0f}"
                "<extra></extra>"
            )
        )

        fig_revenue.update_yaxes(tickformat=",.0f")
        fig_revenue.update_layout(
            yaxis_title="IDR (Rp)",
            xaxis_title="Outlet",
            showlegend=False
        )

        st.plotly_chart(fig_revenue, use_container_width=True)
    else:
        st.info("No revenue data available for the selected period.")


# Estimated monthly staff cost
with chart_col2:
    st.subheader("Estimated Monthly Staff Cost by Outlet")

    cost_chart_data = summary.sort_values(
        "monthly_staff_cost",
        ascending=False
    ).copy()

    fig_cost = px.bar(
        cost_chart_data,
        x="outlet_id",
        y="monthly_staff_cost",
        labels={
            "outlet_id": "Outlet",
            "monthly_staff_cost": "Estimated Monthly Staff Cost (IDR)"
        },
        text="monthly_staff_cost"
    )

    fig_cost.update_traces(
        texttemplate="%{y:,.0f}",
        textposition="outside",
        hovertemplate=(
            "Outlet: %{x}<br>"
            "Estimated Monthly Staff Cost: Rp%{y:,.0f}"
            "<extra></extra>"
        )
    )

    fig_cost.update_yaxes(tickformat=",.0f")
    fig_cost.update_layout(
        yaxis_title="IDR (Rp)",
        xaxis_title="Outlet",
        showlegend=False
    )

    st.plotly_chart(fig_cost, use_container_width=True)


# =========================================================
# 12. COST ADJUSTMENT ANALYSIS
# =========================================================

st.divider()
st.header("Staff Cost Adjustment Analysis")

st.write(
    f"Target SCR threshold: **{threshold:.2f}%**"
)

st.caption(
    "Cost adjustment compares the target monthly staff cost at the selected "
    "threshold with the current estimated monthly staff cost. "
    "A negative amount indicates a cost reduction gap; a positive amount "
    "indicates additional cost capacity."
)

adjustment_display = summary[
    [
        "outlet_id",
        "avg_monthly_revenue",
        "monthly_staff_cost",
        "target_staff_cost",
        "cost_adjustment",
        "avg_staff_cost_per_employee",
        "adjustment_interpretation"
    ]
].copy()

adjustment_display = adjustment_display.rename(
    columns={
        "outlet_id": "Outlet",
        "avg_monthly_revenue": "Average Monthly Revenue",
        "monthly_staff_cost": "Estimated Monthly Staff Cost",
        "target_staff_cost": "Target Monthly Staff Cost",
        "cost_adjustment": "Cost Adjustment",
        "avg_staff_cost_per_employee": "Average Cost per Employee",
        "adjustment_interpretation": "Employee Cost Equivalent"
    }
)

for column in [
    "Average Monthly Revenue",
    "Estimated Monthly Staff Cost",
    "Target Monthly Staff Cost",
    "Average Cost per Employee"
]:
    adjustment_display[column] = adjustment_display[column].apply(format_idr)

adjustment_display["Cost Adjustment"] = (
    summary["cost_adjustment"].apply(format_signed_idr).values
)

st.dataframe(
    adjustment_display,
    use_container_width=True,
    hide_index=True
)

st.caption(
    "Employee equivalents represent approximate cost equivalence, "
    "not a direct recommendation to hire or reduce actual headcount. "
    "A high SCR does not by itself prove overstaffing."
)


# =========================================================
# 13. MONTHLY REVENUE TREND
# =========================================================

st.divider()
st.header("Monthly Performance Trends")

st.subheader("Monthly Revenue Trend")

if not filtered_monthly_revenue.empty:
    revenue_trend = filtered_monthly_revenue.copy()
    revenue_trend["outlet_label"] = revenue_trend["outlet_id"].astype(str)

    fig_revenue_trend = px.line(
        revenue_trend.sort_values("month_label"),
        x="month_label",
        y="monthly_revenue",
        color="outlet_label",
        markers=True,
        labels={
            "month_label": "Month",
            "monthly_revenue": "Monthly Revenue (IDR)",
            "outlet_label": "Outlet"
        }
    )

    fig_revenue_trend.update_yaxes(tickformat=",.0f")
    fig_revenue_trend.update_traces(
        hovertemplate=(
            "Month: %{x}<br>"
            "Revenue: Rp%{y:,.0f}"
            "<extra></extra>"
        )
    )

    st.plotly_chart(
        fig_revenue_trend,
        use_container_width=True
    )
else:
    st.info("No monthly revenue data available.")


# =========================================================
# 14. MONTHLY SCR TREND
# =========================================================

st.subheader("Monthly Staff Cost Ratio Trend")

if not filtered_monthly_analysis.empty:
    scr_trend = filtered_monthly_analysis.copy()
    scr_trend["outlet_label"] = scr_trend["outlet_id"].astype(str)

    fig_scr_trend = px.line(
        scr_trend.sort_values("month_label"),
        x="month_label",
        y="staff_cost_ratio",
        color="outlet_label",
        markers=True,
        labels={
            "month_label": "Month",
            "staff_cost_ratio": "Staff Cost Ratio (%)",
            "outlet_label": "Outlet"
        }
    )

    fig_scr_trend.add_hline(
        y=threshold,
        line_dash="dash",
        annotation_text=f"Threshold: {threshold:.2f}%"
    )

    fig_scr_trend.update_yaxes(
        ticksuffix="%",
        tickformat=".2f"
    )

    fig_scr_trend.update_traces(
        hovertemplate=(
            "Month: %{x}<br>"
            "SCR: %{y:.2f}%"
            "<extra></extra>"
        )
    )

    st.plotly_chart(
        fig_scr_trend,
        use_container_width=True
    )
else:
    st.info("No monthly SCR data available.")


# =========================================================
# 15. MONTHLY DETAIL TABLE WITH PAGINATION
# =========================================================

st.divider()
st.header("Monthly Financial Details")

st.write(
    "Review monthly revenue, estimated staff cost, and SCR "
    "for each selected outlet."
)

monthly_detail = filtered_monthly_analysis[
    [
        "outlet_id",
        "month_label",
        "monthly_revenue",
        "monthly_staff_cost",
        "staff_cost_ratio"
    ]
].copy()

monthly_detail = monthly_detail.sort_values(
    ["month_label", "outlet_id"]
).reset_index(drop=True)

if monthly_detail.empty:
    st.info("No monthly records available for the selected filters.")

else:
    # Number of records shown on each page
    records_per_page = 10

    total_records = len(monthly_detail)

    total_pages = math.ceil(total_records / records_per_page)

    # Initialize page state
    if "monthly_page" not in st.session_state:
        st.session_state["monthly_page"] = 0

    # Keep page number valid after changing filters
    st.session_state["monthly_page"] = min(
        st.session_state["monthly_page"],
        total_pages - 1
    )

    current_page = st.session_state["monthly_page"]

    start_index = current_page * records_per_page
    end_index = min(
        start_index + records_per_page,
        total_records
    )

    page_data = monthly_detail.iloc[
        start_index:end_index
    ].copy()

    # Format values for display
    page_data["monthly_revenue"] = (
        page_data["monthly_revenue"].apply(format_idr)
    )

    page_data["monthly_staff_cost"] = (
        page_data["monthly_staff_cost"].apply(format_idr)
    )

    page_data["staff_cost_ratio"] = (
        page_data["staff_cost_ratio"].apply(format_percentage)
    )

    page_data = page_data.rename(
        columns={
            "outlet_id": "Outlet",
            "month_label": "Month",
            "monthly_revenue": "Monthly Revenue",
            "monthly_staff_cost": "Estimated Monthly Staff Cost",
            "staff_cost_ratio": "SCR"
        }
    )

    st.caption(
        f"Showing {start_index + 1:,}–{end_index:,} "
        f"of {total_records:,} records"
    )

    st.dataframe(
        page_data,
        use_container_width=True,
        hide_index=True
    )

    # Pagination controls
    previous_col, page_col, next_col = st.columns(
        [1, 2, 1]
    )

    with previous_col:
        st.button(
            "← Previous",
            on_click=previous_page,
            disabled=(current_page == 0),
            use_container_width=True
        )

    with page_col:
        st.markdown(
            f"<div style='text-align:center; padding-top:8px;'>"
            f"Page {current_page + 1:,} of {total_pages:,}"
            f"</div>",
            unsafe_allow_html=True
        )

    with next_col:
        st.button(
            "Next →",
            on_click=next_page,
            disabled=(current_page >= total_pages - 1),
            use_container_width=True
        )


# =========================================================
# 16. RECOMMENDATION SUMMARY
# =========================================================

st.divider()
st.header("Outlet Recommendations")

recommendation_display = summary[
    [
        "outlet_id",
        "staff_cost_ratio",
        "financial_status",
        "recommendation"
    ]
].copy()

recommendation_display["staff_cost_ratio"] = (
    recommendation_display["staff_cost_ratio"].apply(format_percentage)
)

recommendation_display = recommendation_display.rename(
    columns={
        "outlet_id": "Outlet",
        "staff_cost_ratio": "SCR",
        "financial_status": "Financial Status",
        "recommendation": "Recommendation"
    }
)

st.dataframe(
    recommendation_display,
    use_container_width=True,
    hide_index=True
)
