"""Shared constants, default assumptions and industry benchmark values."""

# ---------------------------------------------------------------------------
# Time and accounting assumptions
# ---------------------------------------------------------------------------
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36          # equipment depreciated straight-line over 3 years
NEVER_PAYBACK_MONTHS = 999.0      # sentinel used when the store never pays back

# ---------------------------------------------------------------------------
# Forecasting defaults
# ---------------------------------------------------------------------------
BASE_ORDER_CONVERSION = 0.6       # share of in-store visitors who place an order (base)
DEFAULT_SUBSIDY_RATE = 0.05       # platform subsidy rate (5%)
DEFAULT_PRICE_ELASTICITY = 1.5    # price elasticity coefficient
DEFAULT_CATEGORY_INFLUENCE = 1.0  # category structure influence factor

WEEKLY_PERIOD = 7
FORECAST_WEEKS = 4
HOLIDAY_MULTIPLIER = 1.3
HOLIDAY_DAY_INDEXES = (10, 11, 12)  # a three-day holiday inside the 4-week window
# Relative day-of-week pattern, Monday..Sunday
DAY_PATTERN = (0.90, 0.90, 0.95, 1.00, 1.10, 1.25, 1.20)

BUSINESS_CIRCLE_EXPOSURE = {
    "commercial": 1.20,
    "office": 1.10,
    "residential": 0.95,
    "campus": 1.00,
    "tourist": 1.25,
    "transport hub": 1.30,
    "community": 0.90,
}
TIER1_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER1_LOCATION_BONUS = 1.15

# ---------------------------------------------------------------------------
# Tiered cost structure
# ---------------------------------------------------------------------------
INGREDIENT_TIER_ORDERS = 6000       # monthly orders needed for bulk purchasing discount
INGREDIENT_TIER_DISCOUNT = 0.05     # relative reduction of ingredient cost ratio
DELIVERY_REBATE_ORDERS = 5000       # monthly orders needed for delivery subsidy rebate
DELIVERY_REBATE_RATE = 0.02         # rebate as share of revenue

# ---------------------------------------------------------------------------
# Industry benchmarks
# ---------------------------------------------------------------------------
GROSS_MARGIN_BENCHMARK = 0.60
RENT_RATIO_BENCHMARK = 0.12
LABOR_RATIO_BENCHMARK = 0.30
VARIABLE_FEE_BENCHMARK = 0.25       # commission + platform fee
MARGIN_SAFETY_TARGET = 0.20

# name -> (low, high, description)
BENCHMARKS = {
    "conversion_rate": (0.15, 0.35, "in-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging cost ratio"),
    "commission_rate": (0.0, 0.20, "platform commission rate"),
    "platform_fee_rate": (0.0, 0.06, "platform fee rate"),
}

# ---------------------------------------------------------------------------
# Parameter range checks: name -> (min, max)
# ---------------------------------------------------------------------------
RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1000000000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 2.0),
}

# ---------------------------------------------------------------------------
# Parameter ordering
# ---------------------------------------------------------------------------
ADJUSTABLE_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence")

PARAMETER_ENTRY_ORDER = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
) + ADJUSTABLE_FIELDS
