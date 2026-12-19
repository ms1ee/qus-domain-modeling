"""Shared constants: default parameters, industry benchmarks and lookup tables."""

# ---------------------------------------------------------------------------
# Default operational parameters
# ---------------------------------------------------------------------------
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

DEFAULT_INPUTS = {
    "city": "",
    "area": "",
    "business_circle_type": "residential",
    "longitude": 116.40,
    "latitude": 39.90,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 10000.0,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.02,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

DEFAULT_CATEGORIES = {"main": 0.5, "beverage": 0.3, "snack": 0.2}

# ---------------------------------------------------------------------------
# Financial model constants
# ---------------------------------------------------------------------------
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36          # equipment depreciation horizon
PAYBACK_NEVER_MONTHS = 999.0      # sentinel payback value when the store never pays back
PAYBACK_TARGET_MONTHS = 24.0      # investor-style payback target used in suggestions
GROSS_MARGIN_BENCHMARK_PCT = 60.0 # minimum healthy gross margin (percent)
SENSITIVITY_SHOCK = 0.10          # +/- 10% perturbation for sensitivity analysis

# Order volume forecasting model
BASE_ORDER_CONVERSION = 0.92      # ceiling of order conversion before price effects
PRICE_SENSITIVITY_COEFFICIENT = 0.2
REFERENCE_PRICE = 30.0            # benchmark average item price (currency units)

BUSINESS_CIRCLE_EXPOSURE = {
    "cbd": 1.30,
    "office": 1.15,
    "university": 1.15,
    "commercial": 1.20,
    "residential": 1.00,
    "community": 0.95,
    "tourist": 1.20,
    "transit": 1.25,
    "industrial": 0.85,
}
DEFAULT_EXPOSURE_FACTOR = 1.0
BUSINESS_CIRCLE_TYPES = tuple(BUSINESS_CIRCLE_EXPOSURE.keys())

CATEGORY_APPEAL = {
    "main": 1.05,
    "staple": 1.00,
    "beverage": 1.10,
    "snack": 0.95,
    "dessert": 1.00,
}
DEFAULT_CATEGORY_APPEAL = 1.0

# Price index per category relative to the store's average item price
CATEGORY_PRICE_INDEX = {
    "main": 1.00,
    "staple": 0.90,
    "beverage": 0.50,
    "snack": 0.60,
    "dessert": 0.70,
}

# Tiered cost structures: (minimum daily orders, adjustment)
INGREDIENT_BULK_TIERS = ((1000, 0.10), (600, 0.05))   # relative discount on ingredient ratio
DELIVERY_SUBSIDY_TIERS = ((800, 0.02), (400, 0.01))   # absolute reduction of platform fee rate

# Time series (STL) simulation settings
HOLIDAY_RANGES = (
    ((1, 1), (1, 3)),
    ((5, 1), (5, 5)),
    ((10, 1), (10, 7)),
)
WEEKDAY_EFFECT = (0.92, 0.95, 0.97, 0.98, 1.05, 1.18, 1.12)  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.35
ANNUAL_TREND = 0.04
WOBBLE_AMPLITUDE = 0.02
SEASONAL_PROFILE_YEAR = 2025

# ---------------------------------------------------------------------------
# Validation ranges and benchmarks
# ---------------------------------------------------------------------------
VALID_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

# field -> (low, high, description) industry-standard benchmark ranges
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost ratio (share of price)"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost ratio (share of price)"),
    "commission_rate": (0.05, 0.20, "platform commission rate"),
    "platform_fee_rate": (0.0, 0.03, "payment / platform service fee rate"),
    "conversion_rate": (0.10, 0.60, "in-store conversion rate"),
}
