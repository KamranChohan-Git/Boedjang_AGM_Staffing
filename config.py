from pathlib import Path

# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Data configuration
RAW_DATA_PATH = BASE_DIR / "data" / "raw" / "raw_splitted.xlsx"

# Dashboard configuration
DEFAULT_SCR_THRESHOLD = 15.0
