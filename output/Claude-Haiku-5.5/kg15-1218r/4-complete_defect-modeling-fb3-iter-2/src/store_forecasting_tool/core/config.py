"""Shared paths, constants and industry benchmark values."""

from __future__ import annotations

from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = CORE_DIR.parent                 # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                  # src
TASK_ROOT = SRC_DIR.parent                    # task root (sibling of src/)
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
PAYBACK_WARNING_MONTHS = 36

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0

BASE_ORDER_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.95
CATEGORY_MATCH_FLOOR = 0.6
TIER1_CITY_EXPOSURE_FACTOR = 1.15
TIER1_CITIES = frozenset({"beijing", "shanghai", "guangzhou", "shenzhen"})

# Base exposure rate by business district type (share of passing customers that see the store)
DISTRICT_EXPOSURE = {
    "commercial": 0.40,
    "office": 0.35,
    "transport hub": 0.45,
    "campus": 0.30,
    "tourist": 0.38,
    "residential": 0.22,
    "community": 0.20,
}
DEFAULT_DISTRICT_EXPOSURE = 0.25
KNOWN_BUSINESS_CIRCLE_TYPES = frozenset(DISTRICT_EXPOSURE)

HOLIDAY_UPLIFT = 1.3
SENSITIVITY_SHIFT = 0.10
BENCHMARK_DEVIATION_TOLERANCE = 0.5
CATEGORY_TOLERANCE = 0.01

# Tiered cost rules: (threshold, discount)
INGREDIENT_BULK_TIERS = ((100000.0, 0.03), (200000.0, 0.06))   # monthly revenue thresholds
DELIVERY_SUBSIDY_TIERS = ((1500.0, 0.20),)                     # monthly order thresholds

# Rate-type metrics (entered as percentages in the CLI, stored as decimals)
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

# metric -> (valid minimum, valid maximum, industry benchmark or None)
BENCHMARKS = {
    "longitude": (-180.0, 180.0, None),
    "latitude": (-90.0, 90.0, None),
    "avg_item_price": (5.0, 500.0, 45.0),
    "daily_customers": (10.0, 20000.0, 800.0),
    "conversion_rate": (0.01, 0.90, 0.30),
    "ingredient_cost_ratio": (0.10, 0.60, 0.32),
    "packaging_cost_ratio": (0.00, 0.20, 0.04),
    "commission_rate": (0.00, 0.30, 0.18),
    "platform_fee_rate": (0.00, 0.20, 0.03),
    "monthly_rent": (0.0, 500000.0, 25000.0),
    "monthly_labor_cost": (0.0, 2000000.0, 60000.0),
    "monthly_marketing_cost": (0.0, 1000000.0, 8000.0),
    "initial_investment": (1000.0, 50000000.0, 600000.0),
}
