"""Industry benchmark values, validation ranges and model constants."""

from typing import Dict, Tuple

# field -> (minimum, maximum, industry benchmark value, human readable label)
FIELD_RANGES: Dict[str, Tuple[float, float, float, str]] = {
    "longitude": (-180.0, 180.0, 116.4, "longitude"),
    "latitude": (-90.0, 90.0, 39.9, "latitude"),
    "avg_item_price": (1.0, 500.0, 35.0, "average item price"),
    "daily_customers": (1.0, 50000.0, 800.0, "daily passing customers"),
    "conversion_rate": (0.001, 1.0, 0.15, "in-store conversion rate"),
    "ingredient_cost_ratio": (0.05, 0.7, 0.30, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.3, 0.05, "packaging cost ratio"),
    "monthly_rent": (0.0, 1000000.0, 30000.0, "monthly rent"),
    "monthly_labor_cost": (0.0, 2000000.0, 60000.0, "monthly labor cost"),
    "monthly_marketing_cost": (0.0, 500000.0, 8000.0, "monthly marketing cost"),
    "commission_rate": (0.0, 0.35, 0.18, "platform commission rate"),
    "platform_fee_rate": (0.0, 0.15, 0.03, "platform fee rate"),
    "initial_investment": (0.0, 10000000.0, 600000.0, "initial investment"),
}

# Fields whose values are compared against the industry benchmark for warnings.
BENCHMARKED_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
)

# Benchmark deviation (relative) above which a warning is issued.
BENCHMARK_DEVIATION_WARNING = 0.5

# Typical location factor of each business district type (exposure multiplier).
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "tourist": 1.25,
    "transport hub": 1.30,
    "mixed": 1.05,
    "community": 0.95,
    "residential": 0.90,
}

# Benchmark average item price used for the price sensitivity model.
BENCHMARK_PRICE = 35.0

# Baseline order conversion (share of in-store visitors who place an order).
BASE_ORDER_CONVERSION = 0.85

# Benchmark category diversity (1 - sum of squared shares) for a healthy menu mix.
BENCHMARK_CATEGORY_DIVERSITY = 0.60

DAYS_PER_MONTH = 30
CATEGORY_SUM_TOLERANCE = 0.01
KNOWN_BUSINESS_CIRCLE_TYPES = tuple(LOCATION_FACTORS.keys())
