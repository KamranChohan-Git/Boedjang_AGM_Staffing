
import pandas as pd


def create_outlet_operational_summary(staffing_analysis):
    """
    Calculate average operational indicators for each outlet.
    """

    outlet_operational_summary = (
        staffing_analysis.groupby("outlet_id")
        .agg(
            orders_per_staff=("orders_per_staff", "mean"),
            avg_preparation_time=("avg_preparation_time", "mean")
        )
        .reset_index()
    )

    return outlet_operational_summary


def run_operational_analysis(integrated_data):
    """
    Run the complete operational analysis process.
    """

    staffing_analysis = integrated_data["staffing_analysis"]

    outlet_operational_summary = create_outlet_operational_summary(
        staffing_analysis
    )

    operational_data = {
        "outlet_operational_summary": outlet_operational_summary
    }

    return operational_data
