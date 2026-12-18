"""Shared paths and constants for the store planning tool."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                           # src
TASK_ROOT = SRC_DIR.parent                             # task root (sibling of src/)

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"

# Financial conventions
DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5

# Forecasting defaults
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95

# Sensitivity analysis: relative change applied to each parameter (+/-)
SENSITIVITY_STEP = 0.10

# Location factor applied to daily passing customers, by business district type
BUSINESS_CIRCLE_FACTORS = {
    "core business district": 1.20,
    "business district": 1.15,
    "transport hub": 1.20,
    "tourist": 1.15,
    "university": 1.10,
    "office": 1.05,
    "community": 1.00,
    "residential": 0.95,
    "suburban": 0.85,
}
