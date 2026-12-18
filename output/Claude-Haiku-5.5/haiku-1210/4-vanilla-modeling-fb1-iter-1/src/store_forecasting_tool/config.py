"""Shared paths, default parameters, industry benchmarks and lookup tables."""
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent      # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                       # src
TASK_ROOT = SRC_DIR.parent                         # task root
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"

# Default model parameters
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_EXPOSURE_RATE = 0.6

# Financial model constants
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
NEVER_PAYS_BACK = 9999.0          # sentinel used when a store never pays back / never breaks even
BASE_ORDER_CONVERSION = 0.65
BENCHMARK_AVG_PRICE = 30.0
PRICE_SENSITIVITY_SCALE = 0.2
SENSITIVITY_SHOCK = 0.10          # +/-10% shock used for sensitivity ranking
HOLIDAY_DAY_MULTIPLIERS = (1.35, 1.25, 1.10)

# Location factor -> exposure rate (business district type)
LOCATION_EXPOSURE = {
    "commercial core": 0.85,
    "business district": 0.80,
    "transport hub": 0.80,
    "office": 0.75,
    "tourist": 0.75,
    "university": 0.70,
    "residential": 0.60,
    "community": 0.55,
}

# Category appeal factor used for category-match scoring
CATEGORY_APPEAL = {
    "beverage": 1.10,
    "snack": 1.05,
    "dessert": 1.05,
    "main": 1.00,
    "set meal": 1.00,
    "staple": 0.95,
}

# Relative price index per category (normalised to a weighted average of 1.0)
CATEGORY_PRICE_INDEX = {
    "beverage": 0.50,
    "snack": 0.60,
    "dessert": 0.70,
    "staple": 0.90,
    "main": 1.20,
    "set meal": 1.40,
}

# Industry benchmark values
BENCHMARKS = {
    "gross_profit_margin": 0.60,
    "net_profit_margin": 0.10,
    "payback_period_months": 24.0,
    "rent_ratio": 0.10,
    "labor_ratio": 0.25,
    "ingredient_cost_ratio": 0.30,
    "conversion_rate": 0.35,
    "avg_item_price": 30.0,
}

# Metrics where a larger value is better; all others are "lower is better"
HIGHER_IS_BETTER = {"gross_profit_margin", "net_profit_margin", "conversion_rate", "avg_item_price"}
