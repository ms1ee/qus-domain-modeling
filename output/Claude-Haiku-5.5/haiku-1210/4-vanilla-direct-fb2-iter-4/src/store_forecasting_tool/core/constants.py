"""Shared constants, default parameters and industry benchmark values."""

# Operating assumptions
OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 36

# Default model parameters
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.9

# Tiered cost structure
BULK_PURCHASE_THRESHOLD = 300          # daily orders
BULK_INGREDIENT_DISCOUNT = 0.05        # 5% off ingredient ratio
DELIVERY_SUBSIDY_THRESHOLD = 400       # daily orders
DELIVERY_SUBSIDY_DISCOUNT = 0.10       # 10% off platform fee rate

# Sensitivity analysis
SENSITIVITY_STEP = 0.10

# Location exposure factors by business district type
LOCATION_EXPOSURE_FACTORS = {
    "core commercial": 1.20,
    "transport hub": 1.25,
    "office": 1.10,
    "tourist": 1.15,
    "campus": 1.05,
    "community": 0.95,
    "residential": 0.90,
}
DEFAULT_EXPOSURE_FACTOR = 1.0

# Benchmark category mix used for category-match scoring
IDEAL_CATEGORY_MIX = {
    "main": 0.45,
    "side": 0.25,
    "drink": 0.20,
    "dessert": 0.10,
}

# Time-series simulation settings
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_OF_WEEK_FACTORS = [1.0, 1.0, 1.0, 1.0, 1.1, 1.25, 1.2]
HOLIDAY_MULTIPLIER = 1.4
SIMULATION_START = "2024-01-01"
SIMULATION_DAYS = 366
HOLIDAY_RANGES = [
    ("2024-01-01", "2024-01-01"),
    ("2024-02-10", "2024-02-17"),
    ("2024-04-04", "2024-04-06"),
    ("2024-05-01", "2024-05-05"),
    ("2024-06-08", "2024-06-10"),
    ("2024-09-15", "2024-09-17"),
    ("2024-10-01", "2024-10-07"),
]

# Industry benchmark ranges (min, max)
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.06),
    "commission_rate": (0.10, 0.20),
    "platform_fee_rate": (0.00, 0.08),
    "conversion_rate": (0.20, 0.45),
    "labor_cost_ratio": (0.15, 0.30),
    "rent_cost_ratio": (0.05, 0.15),
    "marketing_cost_ratio": (0.00, 0.05),
    "channel_cost_ratio": (0.00, 0.25),
}
