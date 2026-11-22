
from src.data_cleaning import (
    load_raw_data,
    clean_all_data
)

from src.financial_analysis import (
    run_financial_analysis
)

from src.recommendation_engine import (
    run_recommendation_engine
)


def run_pipeline(
    file_path,
    threshold=15
):
    """
    Run the complete data processing and analysis pipeline.
    """

    # 1. Load raw data
    raw_data = load_raw_data(file_path)

    # 2. Clean all datasets
    cleaned_data, cleaning_audit = clean_all_data(
        raw_data
    )

    # 3. Run financial analysis
    financial_results = run_financial_analysis(
        cleaned_data
    )

    # 4. Run recommendation engine
    recommendation_results = run_recommendation_engine(
        financial_results,
        threshold=threshold
    )

    # 5. Collect all results
    pipeline_results = {
        "cleaned_data": cleaned_data,
        "cleaning_audit": cleaning_audit,
        "financial_data": financial_results,
        "recommendation_data": recommendation_results
    }

    return pipeline_results
