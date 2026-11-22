
import pandas as pd


def generate_staff_cost_recommendations(
    outlet_financial_summary,
    threshold=15
):
    """
    Generate recommendations based on Staff Cost Ratio
    and a configurable threshold.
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

    # Generate recommendations
    recommendation_mapping = {
        "Within Threshold": "Maintain Current Staff Cost",
        "Above Threshold": "Review Staff Cost",
        "Insufficient Financial Data": "Review Financial Data"
    }

    recommendations["recommendation"] = (
        recommendations["financial_status"]
        .map(recommendation_mapping)
    )

    return recommendations


def run_recommendation_engine(
    financial_data,
    threshold=15
):
    """
    Run the recommendation engine.
    """

    outlet_financial_summary = financial_data[
        "outlet_financial_summary"
    ]

    recommendations = generate_staff_cost_recommendations(
        outlet_financial_summary,
        threshold
    )

    return {
        "staffing_recommendations": recommendations,
        "threshold_used": threshold
    }
