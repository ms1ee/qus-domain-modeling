"""Shared paths and business constants for the store forecasting tool."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

DAYS_PER_MONTH = 30
# Straight-line depreciation horizon for the initial investment (equipment).
DEPRECIATION_MONTHS = 60

# Platform / pricing defaults
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Order forecasting chain
BASE_ORDER_CONVERSION_RATE = 0.70
CATEGORY_MATCH_BASE = 0.90
CATEGORY_MATCH_RANGE = 0.20
DEFAULT_LOCATION_EXPOSURE_FACTOR = 1.0
BUSINESS_CIRCLE_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "business": 1.15,
    "office": 1.15,
    "tourist": 1.25,
    "transport hub": 1.30,
    "university": 1.10,
    "mixed": 1.10,
    "residential": 1.00,
    "community": 0.95,
}

# Synthetic demand profile used for fluctuation curves (Mon..Sun)
WEEKDAY_DEMAND_PROFILE = (1.00, 1.00, 1.00, 1.05, 1.15, 1.35, 1.30)
HOLIDAY_DEMAND_LIFT = 1.40
SIMULATION_WEEKS = 8
# Day indexes (0-based within the simulated horizon) that are public holidays
HOLIDAY_DAY_INDICES = frozenset({21, 22, 23, 49, 50})

# Tiered cost structures: (threshold, discount) sorted ascending by threshold
# Ingredient bulk purchasing: discount by monthly revenue (CNY)
INGREDIENT_BULK_TIERS = ((0.0, 0.0), (150000.0, 0.03), (300000.0, 0.06))
# Delivery subsidy: reduction of platform fee rate by average daily orders
DELIVERY_SUBSIDY_TIERS = ((0.0, 0.0), (250.0, 0.01), (400.0, 0.02))

# Industry benchmarks: metric -> (benchmark value, "higher" or "lower" is better)
BENCHMARKS = {
    "gross_profit_margin": (0.60, "higher"),
    "contribution_margin_rate": (0.45, "higher"),
    "conversion_rate": (0.25, "higher"),
    "ingredient_cost_ratio": (0.32, "lower"),
    "packaging_cost_ratio": (0.04, "lower"),
    "payback_period_months": (24.0, "lower"),
}
