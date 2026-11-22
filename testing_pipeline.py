from src.pipeline import run_pipeline
from src.recommendation_engine import run_recommendation_engine

results = run_pipeline(
    file_path="data/raw/raw_splitted.xlsx",
    threshold=15
)

print("Cleaning Audit:")
print(results["cleaning_audit"])

print("\nOutlet Financial Summary:")
print(
    results["financial_data"]["outlet_financial_summary"]
)

print("\nStaffing Recommendations:")
print(
    results["recommendation_data"]["staffing_recommendations"]
)

for threshold in [15, 25, 35, 50]:
    result = run_recommendation_engine(
        results["financial_data"],
        threshold=threshold
    )

    print(f"\nThreshold: {threshold}%")
    print(
        result["staffing_recommendations"][
            ["outlet_id", "staff_cost_ratio",
             "financial_status", "recommendation"]
        ]
    )