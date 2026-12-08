
import pandas as pd


def calculate_monthly_revenue(hourly_demand):
    """
    Calculate monthly revenue for each outlet.
    """

    df = hourly_demand.copy()

    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.to_period("M")

    monthly_revenue = (
        df.groupby(["outlet_id", "month"])
        .agg(
            monthly_revenue=("revenue_idr", "sum"),
            active_dates=("date", "nunique")
        )
        .reset_index()
    )

    return monthly_revenue


def calculate_monthly_staff_cost(employee_info):
    """
    Calculate estimated monthly staff cost for each outlet.
    """

    monthly_staff_cost = (
        employee_info.groupby("outlet_id")
        .agg(
            total_employees=("staff_id", "nunique"),
            monthly_staff_cost=(
                "estimated_monthly_staff_cost", "sum"
            )
        )
        .reset_index()
    )

    return monthly_staff_cost



def create_financial_analysis(monthly_revenue, monthly_staff_cost):
    """
    Combine monthly revenue and estimated staff cost,
    then calculate Staff Cost Ratio.
    """

    financial_analysis = pd.merge(
        monthly_revenue,
        monthly_staff_cost,
        on="outlet_id",
        how="left",
        validate="many_to_one"
    )

    # Check whether every outlet has staff cost information
    if financial_analysis["monthly_staff_cost"].isna().any():
        missing_outlets = (
            financial_analysis.loc[
                financial_analysis["monthly_staff_cost"].isna(),
                "outlet_id"
            ].unique().tolist()
        )

        raise ValueError(
            f"Missing staff cost information for outlets: "
            f"{missing_outlets}"
        )

    # Calculate monthly Staff Cost Ratio
    financial_analysis["staff_cost_ratio"] = (
        financial_analysis["monthly_staff_cost"]
        / financial_analysis["monthly_revenue"].replace(
            0, float("nan")
        )
    ) * 100

    return financial_analysis



def create_outlet_financial_summary(financial_analysis, employee_info=None):
    """
    Create financial summary for each outlet.
    """

    outlet_financial_summary = (
        financial_analysis.groupby("outlet_id")
        .agg(
            total_revenue=("monthly_revenue", "sum"),
            avg_monthly_revenue=("monthly_revenue", "mean"),
            monthly_staff_cost=("monthly_staff_cost", "first"),
            active_months=("month", "nunique")
        )
        .reset_index()
    )

    if employee_info is not None:
        headcount_df = (
            employee_info.groupby("outlet_id")["staff_id"]
            .nunique()
            .reset_index(name="headcount")
        )
        outlet_financial_summary = pd.merge(
            outlet_financial_summary,
            headcount_df,
            on="outlet_id",
            how="left"
        )
        outlet_financial_summary["avg_cost_per_staff"] = (
            outlet_financial_summary["monthly_staff_cost"]
            / outlet_financial_summary["headcount"].replace(0, float("nan"))
        )

    outlet_financial_summary["staff_cost_ratio"] = (
        outlet_financial_summary["monthly_staff_cost"]
        / outlet_financial_summary["avg_monthly_revenue"].replace(
            0, float("nan")
        )
    ) * 100

    return outlet_financial_summary


def run_financial_analysis(cleaned_data):
    """
    Run the complete financial analysis process.
    """

    monthly_revenue = calculate_monthly_revenue(
        cleaned_data["hourly_demand"]
    )

    monthly_staff_cost = calculate_monthly_staff_cost(
        cleaned_data["employee_info"]
    )

    financial_analysis = create_financial_analysis(
        monthly_revenue,
        monthly_staff_cost
    )

    outlet_financial_summary = create_outlet_financial_summary(
        financial_analysis,
        cleaned_data["employee_info"]
    )

    financial_data = {
        "monthly_revenue": monthly_revenue,
        "monthly_staff_cost": monthly_staff_cost,
        "financial_analysis": financial_analysis,
        "outlet_financial_summary": outlet_financial_summary
    }

    return financial_data
