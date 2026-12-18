"""Platform-wide configuration constants."""

from pathlib import Path

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "reports"

DATA_PROCESSING_MODULES = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
