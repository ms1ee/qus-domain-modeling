"""Shared constants, default parameters, industry benchmarks and file locations."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent
TASK_ROOT = SRC_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

# Platform subsidy and price elasticity model defaults
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Order conversion model
BASE_ORDER_CONVERSION = 0.85

# Financial model
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10

# Time series (STL-style) fluctuation model
HISTORY_DAYS = 56
HISTORY_SEED = 2024
HISTORY_NOISE = 0.03
WEEKLY_PATTERN = (0.92, 0.88, 0.90, 0.95, 1.08, 1.28, 1.19)  # Mon..Sun
HOLIDAY_DAYS = (10, 24, 38, 52)
HOLIDAY_BOOST = 1.35

# Exposure factors by business district type (matched by keyword)
LOCATION_FACTORS = {
    "cbd": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "transit": 1.20,
    "office": 1.15,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Category appeal used for category-match of in-store conversion
CATEGORY_APPEAL = {
    "combo": 1.10,
    "drink": 1.05,
    "drinks": 1.05,
    "dessert": 1.05,
    "rice": 1.00,
    "noodles": 1.00,
    "main": 1.00,
    "snack": 0.95,
    "salad": 0.95,
}
DEFAULT_CATEGORY_APPEAL = 1.0

# Price index of categories relative to the store average item price
CATEGORY_PRICE_INDEX = {
    "combo": 1.40,
    "main": 1.00,
    "rice": 1.00,
    "noodles": 1.00,
    "dessert": 0.70,
    "snack": 0.60,
    "drink": 0.50,
    "drinks": 0.50,
    "salad": 0.90,
}

# Industry benchmark values for critical metrics
BENCHMARKS = {
    "gross_profit_margin": 0.60,
    "net_profit_margin": 0.10,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "conversion_rate": 0.25,
    "rent_cost_ratio": 0.10,
    "labor_cost_ratio": 0.25,
    "commission_and_platform_ratio": 0.25,
    "payback_period_months": 24.0,
}

BENCHMARK_HIGHER_IS_BETTER = {
    "gross_profit_margin": True,
    "net_profit_margin": True,
    "conversion_rate": True,
    "ingredient_cost_ratio": False,
    "packaging_cost_ratio": False,
    "rent_cost_ratio": False,
    "labor_cost_ratio": False,
    "commission_and_platform_ratio": False,
    "payback_period_months": False,
}
