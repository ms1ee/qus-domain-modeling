"""Shared constants: paths, default simulation parameters, benchmarks and tiers."""
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]      # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                            # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DAYS_PER_MONTH = 30

# Simulation parameters (editable per project)
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
SENSITIVITY_STEP = 0.10

# Order volume forecasting chain
BASE_IN_STORE_CONVERSION = 0.25
CATEGORY_MATCH_MIN = 0.8
CATEGORY_MATCH_SPAN = 0.4
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS = {
    "core commercial": 1.25,
    "transport hub": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "campus": 1.05,
    "residential": 0.95,
    "community": 0.90,
}
HOLIDAY_UPLIFT = 1.35
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Cost structure
EQUIPMENT_SHARE_OF_INVESTMENT = 0.4
DEPRECIATION_MONTHS = 60
# (monthly order threshold, ingredient discount) - highest satisfied tier applies
TIERED_INGREDIENT_DISCOUNTS = ((3000, 0.05), (6000, 0.10))
# Delivery subsidy: platform fee relative reduction when monthly orders reach threshold
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 4000
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.20
# Relative price index per category keyword (substring match, default 1.0)
CATEGORY_PRICE_INDEX = {
    "main": 1.2,
    "staple": 1.2,
    "dessert": 0.7,
    "side": 0.6,
    "snack": 0.6,
    "drink": 0.4,
    "beverage": 0.4,
}

# Industry-standard benchmark ranges (min, max)
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "conversion_rate": (0.30, 0.60),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.18),
    "channel_cost_ratio": (0.00, 0.25),
    "gross_profit_margin": (0.55, 0.70),
    "rent_to_revenue": (0.05, 0.12),
    "labor_to_revenue": (0.15, 0.25),
    "payback_months": (12.0, 24.0),
}
