
import pandas as pd
import numpy as np


# =========================================================
# 1. LOAD RAW DATA
# =========================================================

EXPECTED_SHEETS = [
    "employee_information",
    "hourly demand",
    "operational_workload",
    "staff_attendance"
]


def load_raw_data(file_path):
    """
    Load all required sheets from the source Excel file.
    The original data is not modified.
    """

    raw_data = pd.read_excel(
        file_path,
        sheet_name=None
    )

    missing_sheets = [
        sheet for sheet in EXPECTED_SHEETS
        if sheet not in raw_data
    ]

    if missing_sheets:
        raise ValueError(
            f"Missing required sheets: {missing_sheets}"
        )

    return raw_data


# =========================================================
# 2. VALIDATE REQUIRED COLUMNS
# =========================================================

REQUIRED_COLUMNS = {
    "employee_information": [
        "staff_id",
        "outlet_id",
        "primary_role",
        "contracted_hours_per_week",
        "hourly_wage_idr",
        "assigned_shift"
    ],

    "hourly demand": [
        "outlet_id",
        "date",
        "shift_id",
        "hour",
        "orders",
        "revenue_idr",
        "item_quantity",
        "dine_in_orders",
        "delivery_orders",
        "takeaway_orders"
    ],

    "operational_workload": [
        "outlet_id",
        "date",
        "shift_id",
        "hour",
        "avg_preparation_time_min"
    ],

    "staff_attendance": [
        "staff_id",
        "outlet_id",
        "date",
        "shift_id",
        "staff_role",
        "clock_in",
        "clock_out"
    ]
}



def validate_columns(raw_data):
    """
    Check whether all required sheets and columns are available.
    """

    missing_sheets = [
        sheet for sheet in EXPECTED_SHEETS
        if sheet not in raw_data
    ]

    if missing_sheets:
        raise ValueError(
            f"Missing required sheets: {missing_sheets}"
        )

    for sheet, required_columns in REQUIRED_COLUMNS.items():

        missing_columns = [
            col for col in required_columns
            if col not in raw_data[sheet].columns
        ]

        if missing_columns:
            raise ValueError(
                f"{sheet} is missing columns: "
                f"{missing_columns}"
            )



# =========================================================
# 3. CLEAN EMPLOYEE INFORMATION
# =========================================================

def clean_employee_information(df):
    """
    Clean employee information and calculate
    estimated monthly staff cost.
    """

    df = df.copy()

    df = df.drop(
        columns=["sheet"],
        errors="ignore"
    )

    original_missing = (
        df["contracted_hours_per_week"].isna()
    )

    imputation_method = pd.Series(
        "Not imputed",
        index=df.index,
        dtype="object"
    )

    # First: mean by primary role and outlet
    group_mean = (
        df.groupby(
            ["primary_role", "outlet_id"],
            dropna=False
        )["contracted_hours_per_week"]
        .transform("mean")
    )

    df["contracted_hours_per_week"] = (
        df["contracted_hours_per_week"]
        .fillna(group_mean)
    )

    group_mean_filled = (
        original_missing &
        df["contracted_hours_per_week"].notna()
    )

    imputation_method.loc[group_mean_filled] = (
        "Mean by role and outlet"
    )

    # Second: mode by primary role
    role_mode = (
        df.groupby(
            "primary_role",
            dropna=False
        )["contracted_hours_per_week"]
        .transform(
            lambda x: (
                x.mode().iloc[0]
                if not x.mode().empty
                else np.nan
            )
        )
    )

    remaining_missing = (
        df["contracted_hours_per_week"].isna()
    )

    df["contracted_hours_per_week"] = (
        df["contracted_hours_per_week"]
        .fillna(role_mode)
    )

    role_mode_filled = (
        remaining_missing &
        df["contracted_hours_per_week"].notna()
    )

    imputation_method.loc[role_mode_filled] = (
        "Mode by role"
    )

    # Third: overall mode as fallback
    overall_mode = (
        df["contracted_hours_per_week"].mode()
    )

    remaining_missing = (
        df["contracted_hours_per_week"].isna()
    )

    if not overall_mode.empty:

        df["contracted_hours_per_week"] = (
            df["contracted_hours_per_week"]
            .fillna(overall_mode.iloc[0])
        )

    overall_mode_filled = (
        remaining_missing &
        df["contracted_hours_per_week"].notna()
    )

    imputation_method.loc[overall_mode_filled] = (
        "Overall mode"
    )

    if df["contracted_hours_per_week"].isna().any():
        raise ValueError(
            "Contracted hours still contain missing values."
        )

    # Company-defined monthly staff cost formula
    df["estimated_monthly_staff_cost"] = (
        df["contracted_hours_per_week"] / 6
    ) * df["hourly_wage_idr"]

    audit = {
        "original_missing": int(original_missing.sum()),
        "mean_by_role_outlet": int(group_mean_filled.sum()),
        "mode_by_role": int(role_mode_filled.sum()),
        "overall_mode": int(overall_mode_filled.sum())
    }

    return df, audit


# =========================================================
# 4. CLEAN HOURLY DEMAND
# =========================================================

def clean_hourly_demand(df):

    df = df.copy()

    df = df.drop(
        columns=["sheet"],
        errors="ignore"
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    if df["date"].isna().any():
        raise ValueError(
            "Hourly demand contains invalid or missing dates."
        )

    return df


# =========================================================
# 5. CLEAN OPERATIONAL WORKLOAD
# =========================================================

def clean_operational_workload(df):

    df = df.copy()

    df = df.drop(
        columns=["sheet"],
        errors="ignore"
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    if df["date"].isna().any():
        raise ValueError(
            "Operational workload contains invalid or missing dates."
        )

    original_missing = (
        df["avg_preparation_time_min"].isna()
    )

    outlet_hour_mean = (
        df.groupby(
            ["outlet_id", "hour"],
            dropna=False
        )["avg_preparation_time_min"]
        .transform("mean")
    )

    df["avg_preparation_time_min"] = (
        df["avg_preparation_time_min"]
        .fillna(outlet_hour_mean)
    )

    if df["avg_preparation_time_min"].isna().any():
        raise ValueError(
            "Preparation time still contains missing values."
        )

    successfully_imputed = (
        original_missing &
        df["avg_preparation_time_min"].notna()
    )

    audit = {
        "original_missing": int(original_missing.sum()),
        "imputed": int(successfully_imputed.sum()),
        "remaining_missing": int(
            df["avg_preparation_time_min"].isna().sum()
        )
    }

    return df, audit


# =========================================================
# 6. CLEAN STAFF ATTENDANCE
# =========================================================


def clean_staff_attendance(df):

    df = df.copy()

    df = df.drop(
        columns=["sheet"],
        errors="ignore"
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    if df["date"].isna().any():
        raise ValueError(
            "Staff attendance contains invalid or missing dates."
        )

    original_missing_clock_out = (
        df["clock_out"].isna()
    )

    # Impute clock-out using the existing shift assumptions
    shift_clock_out = {
        1: "17:00:00",
        2: "22:00:00"
    }

    df["clock_out"] = df["clock_out"].fillna(
        df["shift_id"].map(shift_clock_out)
    )

    if df["clock_out"].isna().any():
        raise ValueError(
            "Clock-out still contains missing values. "
            "Check shift IDs and clock-out data."
        )

    clock_in = pd.to_timedelta(
        df["clock_in"].astype("string"),
        errors="coerce"
    )

    clock_out = pd.to_timedelta(
        df["clock_out"].astype("string"),
        errors="coerce"
    )

    if clock_in.isna().any() or clock_out.isna().any():
        raise ValueError(
            "Invalid clock-in or clock-out values detected."
        )

    # Calculate working duration
    duration = clock_out - clock_in

    # Handle overnight shifts
    duration = duration.where(
        duration >= pd.Timedelta(0),
        duration + pd.Timedelta(days=1)
    )

    # Calculate working hours
    df["working_hours"] = (
        duration.dt.total_seconds() / 3600
    )

    # Validate calculated working hours
    if df["working_hours"].isna().any():
        raise ValueError(
            "Working hours contain missing values."
        )

    if (df["working_hours"] < 0).any():
        raise ValueError("Negative working hours detected.")

    successfully_imputed = (
        original_missing_clock_out &
        df["clock_out"].notna()
    )

    audit = {
        "original_missing_clock_out": int(
            original_missing_clock_out.sum()
        ),
        "imputed_clock_out": int(
            successfully_imputed.sum()
        ),
        "total_working_hours": float(
            df["working_hours"].sum()
        )
    }

    return df, audit



# =========================================================
# 7. RUN ALL CLEANING FUNCTIONS
# =========================================================

def clean_all_data(raw_data):

    validate_columns(raw_data)

    employee_info, employee_audit = (
        clean_employee_information(
            raw_data["employee_information"]
        )
    )

    hourly_demand = clean_hourly_demand(
        raw_data["hourly demand"]
    )

    opr_workload, workload_audit = (
        clean_operational_workload(
            raw_data["operational_workload"]
        )
    )

    staff_atd, attendance_audit = (
        clean_staff_attendance(
            raw_data["staff_attendance"]
        )
    )

    cleaned_data = {
        "employee_info": employee_info,
        "hourly_demand": hourly_demand,
        "opr_workload": opr_workload,
        "staff_atd": staff_atd
    }

    cleaning_audit = {
        "employee_information": employee_audit,
        "operational_workload": workload_audit,
        "staff_attendance": attendance_audit
    }

    return cleaned_data, cleaning_audit
