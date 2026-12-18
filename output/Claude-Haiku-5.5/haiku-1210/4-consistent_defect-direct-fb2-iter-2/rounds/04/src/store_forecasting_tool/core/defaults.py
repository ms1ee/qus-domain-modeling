"""Shared constants, default parameters and industry benchmark values."""

# ---------------------------------------------------------------------------
# Default forecasting parameters
# ---------------------------------------------------------------------------
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# ---------------------------------------------------------------------------
# Financial model constants
# ---------------------------------------------------------------------------
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
BASE_ORDER_CONVERSION = 0.6          # base share of in-store visitors placing an order
CATEGORY_MATCH_BASE = 0.8            # category match factor when diversity is 0
CATEGORY_MATCH_SPAN = 0.4            # additional match factor when diversity is 1
MAX_PAYBACK_MONTHS = 999.0           # sentinel meaning "never pays back"
MAX_BREAK_EVEN_DAILY_ORDERS = 999999.0  # sentinel meaning "break-even unreachable"

# Tiered cost structure: (monthly revenue threshold, ingredient cost multiplier)
INGREDIENT_TIERS = ((400000.0, 0.90), (200000.0, 0.95))
# Delivery subsidy: monthly order threshold and platform fee multiplier
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 4000
DELIVERY_SUBSIDY_PLATFORM_FEE_MULTIPLIER = 0.90

# ---------------------------------------------------------------------------
# Time series (STL) settings
# ---------------------------------------------------------------------------
WEEKDAY_PROFILE = (0.85, 0.85, 0.90, 0.95, 1.10, 1.30, 1.20)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.35
SYNTHETIC_WEEKS = 8
STL_PERIOD = 7

# ---------------------------------------------------------------------------
# Location factors (keyword in business circle type -> exposure multiplier)
# ---------------------------------------------------------------------------
LOCATION_FACTORS = (
    ("business district", 1.30),
    ("cbd", 1.30),
    ("transport", 1.25),
    ("office", 1.15),
    ("commercial", 1.20),
    ("university", 1.10),
    ("campus", 1.10),
    ("tourist", 1.10),
    ("residential", 1.00),
    ("community", 0.95),
    ("school", 0.90),
)
DEFAULT_LOCATION_FACTOR = 1.0

# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
SENSITIVITY_DELTA = 0.10
SENSITIVITY_FACTORS = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

# ---------------------------------------------------------------------------
# CSV import defaults
# ---------------------------------------------------------------------------
DEFAULT_CSV_CONVERSION_RATE = 0.30

# ---------------------------------------------------------------------------
# Parameter entry order (used by the CLI and by key-factor listings)
# ---------------------------------------------------------------------------
PARAMETER_ORDER = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

RATE_FIELDS = frozenset({
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
})

# ---------------------------------------------------------------------------
# Range checks (min, max)
# ---------------------------------------------------------------------------
FIELD_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1000000000.0),
    "subsidy_rate": (0.0, 1.0),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.0, 3.0),
}

# ---------------------------------------------------------------------------
# Industry benchmark ranges (low, high)
# ---------------------------------------------------------------------------
BENCHMARKS = {
    "conversion_rate": (0.25, 0.45),
    "ingredient_cost_ratio": (0.28, 0.36),
    "packaging_cost_ratio": (0.03, 0.06),
    "commission_rate": (0.05, 0.18),
    "platform_fee_rate": (0.01, 0.06),
    "subsidy_rate": (0.0, 0.10),
    "price_elasticity": (1.0, 2.0),
}

FIELD_LABELS = {
    "name": "Project name",
    "city": "City",
    "area": "Region (area)",
    "business_circle_type": "Business district type",
    "longitude": "Longitude",
    "latitude": "Latitude",
    "categories": "Category composition",
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customer exposure",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
    "subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}
