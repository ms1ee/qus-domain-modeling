"""Shared constants: default parameters, industry benchmarks, range limits and model tables."""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Default forecasting parameters
# ---------------------------------------------------------------------------
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# ---------------------------------------------------------------------------
# Order conversion model
# ---------------------------------------------------------------------------
BASE_ORDER_CONVERSION = 0.80
MAX_ORDER_CONVERSION = 0.98
IDEAL_CATEGORY_DIVERSITY = 0.85  # normalised Shannon entropy considered ideal

# Location factor (exposure multiplier) by business circle type keyword.
LOCATION_FACTORS = {
    "transport": 1.20,
    "commercial": 1.15,
    "tourist": 1.12,
    "office": 1.10,
    "mixed": 1.08,
    "campus": 1.05,
    "residential": 1.00,
}

# Typical weekly demand shape (Mon..Sun) by business circle type.
WEEKLY_PATTERNS = {
    "office": [1.10, 1.10, 1.10, 1.08, 1.05, 0.60, 0.50],
    "residential": [0.95, 0.95, 0.96, 0.98, 1.05, 1.15, 1.12],
    "commercial": [0.92, 0.93, 0.95, 1.00, 1.12, 1.25, 1.22],
    "campus": [1.00, 1.02, 1.02, 1.00, 1.05, 0.90, 0.85],
    "tourist": [0.85, 0.85, 0.90, 0.95, 1.10, 1.30, 1.35],
}
DEFAULT_WEEKLY_PATTERN = [0.95, 0.93, 0.95, 1.00, 1.10, 1.25, 1.20]
HOLIDAY_UPLIFT = 1.30

CATEGORY_DEFAULT_MIX = {"main": 0.50, "side": 0.30, "drink": 0.20}

# ---------------------------------------------------------------------------
# Cost model
# ---------------------------------------------------------------------------
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (minimum daily orders, ingredient cost multiplier) - bulk purchasing tiers
BULK_INGREDIENT_TIERS = ((600, 0.90), (300, 0.95))
DELIVERY_SUBSIDY_THRESHOLD = 200
DELIVERY_SUBSIDY_PER_ORDER = 1.5

MAX_PAYBACK_MONTHS = 999.0
NO_BREAK_EVEN_ORDERS = 999999.0

# ---------------------------------------------------------------------------
# Sensitivity / suggestions
# ---------------------------------------------------------------------------
SENSITIVITY_STEP = 0.05
MAX_SUGGESTIONS = 5
SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "category_influence_factor",
    "subsidy_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)

# ---------------------------------------------------------------------------
# Industry benchmarks: (low, high) acceptable ranges
# ---------------------------------------------------------------------------
BENCHMARKS = {
    "conversion_rate": (0.15, 0.45),
    "ingredient_cost_ratio": (0.25, 0.40),
    "packaging_cost_ratio": (0.02, 0.07),
    "commission_rate": (0.08, 0.20),
    "platform_fee_rate": (0.00, 0.06),
    "gross_profit_margin": (0.55, 0.75),
    "rent_revenue_ratio": (0.05, 0.12),
    "labor_revenue_ratio": (0.20, 0.30),
    "marketing_revenue_ratio": (0.02, 0.08),
    "payback_months": (6.0, 24.0),
}

# ---------------------------------------------------------------------------
# Range limits for numeric project fields: (min, max)
# ---------------------------------------------------------------------------
RANGE_LIMITS = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 5000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 1.5),
}

NUMERIC_FIELDS = tuple(RANGE_LIMITS.keys())

# Fields entered as proportions (0-1); values given as 0-100 are auto-converted on import.
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)

# Defaults used when a CSV row omits a value.
DEFAULT_CSV_VALUES = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 25.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 20000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.03,
    "initial_investment": 300000.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

DEFAULT_CSV_TEXT = {
    "city": "",
    "area": "",
    "business_circle_type": "residential",
}
