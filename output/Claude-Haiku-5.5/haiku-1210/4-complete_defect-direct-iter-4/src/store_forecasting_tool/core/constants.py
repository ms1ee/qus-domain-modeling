"""Shared constants: model defaults, lookup tables and industry benchmark values."""

# ---------------------------------------------------------------- general ----
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36  # equipment is depreciated straight-line over 3 years

# ------------------------------------------------- model default parameters --
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# ------------------------------------------------ order forecasting engine ---
# Step 3 of the conversion chain: order conversion based on price sensitivity.
BASE_ORDER_CONVERSION = 0.85
BENCHMARK_PRICE = 30.0            # reference customer unit price (currency)
PRICE_SENSITIVITY_SLOPE = 0.10    # price index moves 10% per 1% deviation * elasticity
PRICE_INDEX_RANGE = (0.5, 1.5)

# Step 1: exposure based on location factors.
TIER1_CITIES = frozenset({"beijing", "shanghai", "shenzhen", "guangzhou"})
TIER1_CITY_EXPOSURE = 1.10
BUSINESS_CIRCLE_EXPOSURE = {
    "commercial": 1.20,
    "transport hub": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "university": 1.05,
    "mixed": 1.00,
    "residential": 0.90,
}

# Step 2: in-store conversion based on category match.
CATEGORY_MATCH = {
    "main": 1.00,
    "set meal": 1.05,
    "rice": 1.00,
    "noodle": 1.00,
    "drink": 0.90,
    "snack": 0.85,
    "dessert": 0.80,
}

# ------------------------------------------------- time series / fluctuation --
# Mon..Sun multipliers; mean is exactly 1.0.
WEEKDAY_PATTERN = (0.88, 0.90, 0.92, 0.95, 1.05, 1.20, 1.10)
WEEK_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HOLIDAY_MULTIPLIER = 1.30
HISTORY_WEEKS = 8
STL_PERIOD = 7
STL_ITERATIONS = 3

# ---------------------------------------------------------- cost structure ---
# (monthly revenue threshold, multiplier applied to ingredient cost ratio)
INGREDIENT_TIERS = ((300000.0, 0.95), (150000.0, 0.97))
DELIVERY_REBATE_ORDER_THRESHOLD = 3000   # monthly orders needed for the rebate
DELIVERY_REBATE_PER_ORDER = 1.0          # platform rebate income per order

# ------------------------------------------------------ analysis parameters ---
SCENARIO_FACTORS = (0.5, 0.75, 1.0, 1.25, 1.5)
SENSITIVITY_PERTURBATION = 0.10
PAYBACK_BENCHMARK_MONTHS = 24
GROSS_MARGIN_BENCHMARK = 0.55
RENT_TO_REVENUE_BENCHMARK = (0.03, 0.12)

# ------------------------------------------------- industry benchmark ranges --
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.06),
    "conversion_rate": (0.20, 0.45),
    "commission_rate": (0.0, 0.20),
    "platform_fee_rate": (0.0, 0.06),
}
