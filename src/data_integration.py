
import pandas as pd


HOURLY_KEYS = ["outlet_id", "date", "shift_id", "hour"]
STAFF_KEYS = ["outlet_id", "date", "shift_id"]


def validate_unique_keys(df, keys, dataset_name):
    """Check whether aggregation keys are unique."""
    duplicates = df.duplicated(subset=keys).sum()

    if duplicates > 0:
        raise ValueError(
            f"{dataset_name} contains {duplicates} duplicate key combinations."
        )

    return duplicates


def integrate_demand_workload(hourly_demand, opr_workload):
    """Merge hourly demand and operational workload."""

    merged = pd.merge(
        hourly_demand,
        opr_workload,
        on=HOURLY_KEYS,
        how="outer",
        indicator=True,
        validate="one_to_one"
    )

    merge_audit = {
        "demand_rows": len(hourly_demand),
        "workload_rows": len(opr_workload),
        "matched_rows": int((merged["_merge"] == "both").sum()),
        "demand_only_rows": int((merged["_merge"] == "left_only").sum()),
        "workload_only_rows": int((merged["_merge"] == "right_only").sum())
    }

    if merge_audit["demand_only_rows"] > 0 or merge_audit["workload_only_rows"] > 0:
        raise ValueError(
            f"Unmatched records found during demand-workload integration: {merge_audit}"
        )

    merged = merged.drop(columns="_merge")

    return merged, merge_audit


def aggregate_staff_attendance(staff_atd):
    """Aggregate attendance by outlet, date, and shift."""

    daily_staff = (
        staff_atd.groupby(STAFF_KEYS)
        .agg(
            attending_staff=("staff_id", "nunique"),
            total_working_hours=("working_hours", "sum")
        )
        .reset_index()
    )

    validate_unique_keys(daily_staff, STAFF_KEYS, "daily_staff")

    return daily_staff


def aggregate_shift_demand_workload(demand_workload):
    """Aggregate demand and workload by outlet, date, and shift."""

    shift_demand_workload = (
        demand_workload.groupby(STAFF_KEYS)
        .agg(
            total_orders=("orders", "sum"),
            total_revenue=("revenue_idr", "sum"),
            total_items=("item_quantity", "sum"),
            avg_preparation_time=("avg_preparation_time_min", "mean"),
            active_hours=("hour", "nunique")
        )
        .reset_index()
    )

    validate_unique_keys(
        shift_demand_workload,
        STAFF_KEYS,
        "shift_demand_workload"
    )

    return shift_demand_workload


def create_staffing_analysis(shift_demand_workload, daily_staff):
    """Combine operational demand and attendance information."""

    staffing_analysis = pd.merge(
        shift_demand_workload,
        daily_staff,
        on=STAFF_KEYS,
        how="left",
        validate="one_to_one"
    )

    staffing_analysis["attending_staff"] = (
        staffing_analysis["attending_staff"].fillna(0)
    )

    staffing_analysis["total_working_hours"] = (
        staffing_analysis["total_working_hours"].fillna(0)
    )

    staffing_analysis["orders_per_staff"] = (
        staffing_analysis["total_orders"] /
        staffing_analysis["attending_staff"].replace(0, float("nan"))
    )

    if len(staffing_analysis) != len(shift_demand_workload):
        raise ValueError(
            "Staffing analysis row count differs from shift demand workload."
        )

    validate_unique_keys(
        staffing_analysis,
        STAFF_KEYS,
        "staffing_analysis"
    )

    return staffing_analysis


def run_data_integration(cleaned_data):
    """Run the complete data integration process."""

    demand_workload, merge_audit = integrate_demand_workload(
        cleaned_data["hourly_demand"],
        cleaned_data["opr_workload"]
    )

    daily_staff = aggregate_staff_attendance(
        cleaned_data["staff_atd"]
    )

    shift_demand_workload = aggregate_shift_demand_workload(
        demand_workload
    )

    staffing_analysis = create_staffing_analysis(
        shift_demand_workload,
        daily_staff
    )

    integrated_data = {
        "demand_workload": demand_workload,
        "daily_staff": daily_staff,
        "shift_demand_workload": shift_demand_workload,
        "staffing_analysis": staffing_analysis
    }

    return integrated_data, merge_audit
