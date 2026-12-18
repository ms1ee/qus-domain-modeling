"""Shared configuration constants for the store planning and forecasting tool."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent  # src
TASK_ROOT = SRC_DIR.parent  # task root (sibling of src/)
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

# Forecasting model parameters (PRD 2.2)
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_ELASTICITY_COEFFICIENT = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85
MAX_RATE = 0.98
DEFAULT_LOCATION_FACTOR = 1.0

# Exposure factors by business district type (location-based exposure prediction)
LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "business district": 1.15,
    "transport hub": 1.25,
    "tourist": 1.10,
    "office": 1.10,
    "university": 1.05,
    "community": 0.95,
    "residential": 0.90,
}

# Time-series settings (STL-style decomposition)
HISTORY_WEEKS = 8
WEEKDAY_FACTORS = (0.88, 0.90, 0.95, 1.00, 1.12, 1.30, 1.25)  # Monday .. Sunday
HOLIDAY_FACTOR = 1.35
HOLIDAY_LENGTH = 3

# Cost model parameters (PRD 2.3)
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (monthly revenue threshold, discount on ingredient cost)
INGREDIENT_DISCOUNT_TIERS = ((0.0, 0.00), (120000.0, 0.03), (250000.0, 0.06))
# (monthly order threshold, reduction of platform fee through delivery subsidies)
PLATFORM_FEE_SUBSIDY_TIERS = ((0.0, 0.00), (3000.0, 0.10), (6000.0, 0.20))
SENSITIVITY_SHOCK = 0.10

# Industry benchmark values for critical metrics
BENCHMARKS = {
    "gross_profit_margin": 0.65,  # minimum acceptable
    "ingredient_cost_ratio": 0.32,  # maximum acceptable
    "labor_cost_ratio": 0.25,
    "rent_cost_ratio": 0.12,
    "marketing_cost_ratio": 0.05,
    "channel_cost_ratio": 0.22,
    "payback_months": 24.0,
    "safety_margin": 0.20,
}

# Defaults used by the CLI prompts and by CSV import for missing values
DEFAULT_TEXT_VALUES = {
    "name": "",
    "city": "Shanghai",
    "area": "Pudong",
    "business_circle_type": "commercial",
}
DEFAULT_NUMERIC_VALUES = {
    "longitude": 121.47,
    "latitude": 31.23,
    "avg_item_price": 45.0,
    "daily_customers": 500.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 25000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.10,
    "initial_investment": 400000.0,
}
