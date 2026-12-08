import pandas as pd


def generate_staff_cost_recommendations(
    outlet_financial_summary,
    threshold=15,
    outlet_operational_summary=None,
    low_productivity_threshold=10.0,
    high_prep_time_threshold=9.5,
):
    """
    Generate staffing recommendations from Staff Cost Ratio and optional
    outlet operational metrics (orders_per_staff, avg_preparation_time).
    """

    if not 0 <= threshold <= 100:
        raise ValueError(
            "Threshold must be between 0 and 100."
        )

    recommendations = outlet_financial_summary.copy()

    # Classify financial status
    recommendations["financial_status"] = "Within Threshold"

    recommendations.loc[
        recommendations["staff_cost_ratio"] > threshold,
        "financial_status"
    ] = "Above Threshold"

    recommendations.loc[
        recommendations["staff_cost_ratio"].isna(),
        "financial_status"
    ] = "Insufficient Financial Data"

    if outlet_operational_summary is not None:
        ops_cols = [
            col for col in [
                "outlet_id",
                "orders_per_staff",
                "avg_preparation_time",
            ]
            if col in outlet_operational_summary.columns
        ]
        recommendations = recommendations.merge(
            outlet_operational_summary[ops_cols],
            on="outlet_id",
            how="left",
        )

        def _classify_combined(row):
            if row["financial_status"] == "Insufficient Financial Data":
                return "Review Financial Data"

            high_cost = row["financial_status"] == "Above Threshold"
            low_prod = (
                pd.notna(row.get("orders_per_staff"))
                and row["orders_per_staff"] < low_productivity_threshold
            )
            slow_prep = (
                pd.notna(row.get("avg_preparation_time"))
                and row["avg_preparation_time"] > high_prep_time_threshold
            )

            if high_cost and low_prod:
                return "Rebalance Shift / Trim Overstaffing"
            if high_cost and slow_prep:
                return "Audit Prep Bottlenecks & Labor Mix"
            if high_cost:
                return "Review Staff Cost"
            if not high_cost and slow_prep:
                return "Optimize Prep Workflow (Hold Headcount)"
            return "Maintain Current Staff Cost"

        recommendations["recommendation"] = recommendations.apply(
            _classify_combined, axis=1
        )
    else:
        recommendation_mapping = {
            "Within Threshold": "Maintain Current Staff Cost",
            "Above Threshold": "Review Staff Cost",
            "Insufficient Financial Data": "Review Financial Data",
        }

        recommendations["recommendation"] = (
            recommendations["financial_status"]
            .map(recommendation_mapping)
        )

    return recommendations


def run_recommendation_engine(
    financial_data,
    threshold=15,
    operational_data=None,
):
    """
    Run the recommendation engine.
    """

    outlet_financial_summary = financial_data[
        "outlet_financial_summary"
    ]

    outlet_operational_summary = None
    if operational_data is not None:
        outlet_operational_summary = operational_data.get(
            "outlet_operational_summary"
        )

    recommendations = generate_staff_cost_recommendations(
        outlet_financial_summary,
        threshold=threshold,
        outlet_operational_summary=outlet_operational_summary,
    )

    return {
        "staffing_recommendations": recommendations,
        "threshold_used": threshold,
    }