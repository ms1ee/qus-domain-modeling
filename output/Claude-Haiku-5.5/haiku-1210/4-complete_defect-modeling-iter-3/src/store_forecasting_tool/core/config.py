"""Shared configuration: filesystem locations and default model parameters."""

from pathlib import Path

_THIS_FILE = Path(__file__).resolve()
# src/store_forecasting_tool/core/config.py
PACKAGE_DIR = _THIS_FILE.parents[1]   # src/store_forecasting_tool
SRC_DIR = _THIS_FILE.parents[2]       # src
TASK_ROOT = _THIS_FILE.parents[3]     # task root (sibling of src/)

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

# Simulation defaults (adjustable per project)
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Forecasting model parameters
BASE_IN_STORE_CONVERSION = 0.6
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS = {
    "core": 1.20,
    "commercial": 1.15,
    "transport": 1.10,
    "office": 1.10,
    "school": 1.05,
    "community": 1.00,
    "tourist": 1.00,
    "residential": 0.95,
}
# Demand weight per category name; unknown categories default to 1.0
CATEGORY_DEMAND_WEIGHTS: dict = {}

# Time series settings (day 0 of the synthetic history is a Monday)
WEEKLY_PATTERN = (0.85, 0.85, 0.90, 0.95, 1.10, 1.25, 1.20)
HISTORY_WEEKS = 8
HOLIDAY_UPLIFT = 1.35

# Cost settings
DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5

# Tiered cost rules: (monthly order threshold, discount rate, description)
INGREDIENT_BULK_TIERS = (
    (6000.0, 0.03, "Bulk purchase: 3% ingredient discount"),
    (9000.0, 0.06, "Bulk purchase: 6% ingredient discount"),
)
DELIVERY_SUBSIDY_TIERS = (
    (7500.0, 0.20, "Delivery subsidy: 20% reduction of platform fee"),
)
