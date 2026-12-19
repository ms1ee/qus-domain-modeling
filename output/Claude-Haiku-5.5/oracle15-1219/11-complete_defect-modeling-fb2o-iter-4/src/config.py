"""Platform-wide configuration constants."""

import os

PLATFORM_NAME = "LocalDataProcessingPlatform"
PLATFORM_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

MAX_TOTAL_SCORE = 100.0

# (name, category, description) for each ProcessingFunction
PROCESSING_FUNCTIONS = [
    ("compare_numbers", "Data Processing",
     "Universal numeric comparison for sorting and threshold judgment"),
    ("filter_data", "Data Processing",
     "Filter a data list with a custom condition function"),
    ("create_adder", "Data Processing",
     "Dynamically generate addition functions from parameters"),
    ("extract_unique", "Data Processing",
     "Extract first-occurring unique elements while keeping order"),
    ("recursive_replace", "Data Processing",
     "Recursively replace elements within nested data structures"),
    ("batch_map_replace", "Data Processing",
     "Batch mapping and replacement for multiple element groups"),
]

FUNCTION_NAMES = [name for name, _, _ in PROCESSING_FUNCTIONS]
