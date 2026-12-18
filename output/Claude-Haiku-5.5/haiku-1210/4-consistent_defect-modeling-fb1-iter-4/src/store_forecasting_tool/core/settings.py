"""Shared paths, default parameters, industry benchmarks and fixed model constants."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]      # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                            # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

# Platform subsidy / price elasticity / category influence defaults
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Forecasting funnel parameters
BASE_ORDER_CONVERSION_RATE = 0.75
DEFAULT_EXPOSURE_RATE = 0.25
EXPOSURE_RATES = {
    "commercial": 0.30,
    "office": 0.35,
    "residential": 0.22,
    "university": 0.28,
    "tourist": 0.32,
    "transit": 0.30,
    "mixed": 0.27,
}
CATEGORY_WEIGHT_KEYWORDS = (
    ("drink", 1.10),
    ("dessert", 1.05),
    ("main", 1.05),
    ("staple", 1.05),
    ("snack", 0.95),
)
CATEGORY_MATCH_MIN = 0.80
CATEGORY_MATCH_MAX = 1.20

# Financial model constants
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_NOT_REACHED_MONTHS = 999.0
UNREACHABLE_VOLUME = 999999.0

# Tiered cost structure: (monthly order threshold, ingredient discount rate, monthly delivery subsidy)
COST_TIERS = (
    (0, 0.00, 0.0),
    (3000, 0.03, 0.0),
    (6000, 0.06, 500.0),
    (9000, 0.08, 1000.0),
)

# Industry benchmark values
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "conversion_rate": (0.20, 0.40),
    "commission_rate": (0.00, 0.18),
    "platform_fee_rate": (0.00, 0.06),
    "target_gross_profit_margin": 0.60,
    "rent_to_revenue_max": 0.12,
    "labor_to_revenue_max": 0.25,
    "marketing_to_revenue_max": 0.08,
    "channel_cost_max": 0.20,
    "target_payback_months": 24.0,
}

# Relative perturbation used for sensitivity analysis (+/-10%)
SENSITIVITY_SWING = 0.10
