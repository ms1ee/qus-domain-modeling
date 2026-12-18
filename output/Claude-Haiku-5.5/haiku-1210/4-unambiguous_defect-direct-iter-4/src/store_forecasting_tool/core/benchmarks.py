"""Industry benchmark values and domain lookup tables."""

import math

# (low, high) industry-standard reference ranges for critical metrics.
INDUSTRY_BENCHMARKS = {
    "conversion_rate": (0.05, 0.30),
    "ingredient_cost_ratio": (0.25, 0.38),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.06),
    "gross_profit_margin": (0.55, 0.80),
    "labor_cost_ratio": (0.18, 0.30),
    "rent_cost_ratio": (0.05, 0.12),
    "marketing_cost_ratio": (0.02, 0.08),
    "net_profit_margin": (0.08, 0.25),
    "payback_period_months": (6.0, 36.0),
}

BENCHMARK_LABELS = {
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "gross_profit_margin": "Gross profit margin",
    "labor_cost_ratio": "Labor cost ratio",
    "rent_cost_ratio": "Rent cost ratio",
    "marketing_cost_ratio": "Marketing cost ratio",
    "net_profit_margin": "Net profit margin",
    "payback_period_months": "Payback period (months)",
}

# Keyword (lower case, matched as substring) -> exposure location factor.
LOCATION_FACTORS = {
    "transport": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "business": 1.15,
    "office": 1.10,
    "residential": 1.00,
    "campus": 0.95,
    "community": 0.95,
    "suburb": 0.85,
}

# Keyword (lower case, matched as substring) -> category appeal weight.
CATEGORY_APPEAL = {
    "combo": 1.08,
    "set": 1.08,
    "main": 1.10,
    "staple": 1.05,
    "rice": 1.05,
    "noodle": 1.05,
    "drink": 1.05,
    "beverage": 1.05,
    "snack": 1.00,
    "side": 1.00,
    "dessert": 0.98,
    "other": 0.95,
}


def check_benchmark(key: str, value: float) -> str | None:
    """Return a warning message if value lies outside its benchmark range."""
    if key not in INDUSTRY_BENCHMARKS:
        return None
    low, high = INDUSTRY_BENCHMARKS[key]
    label = BENCHMARK_LABELS.get(key, key)
    if math.isnan(value):
        return None
    if value < low:
        return (f"{label} = {value:g} is below the industry benchmark range "
                f"[{low:g}, {high:g}]")
    if value > high:
        shown = "unbounded" if math.isinf(value) else f"{value:g}"
        return (f"{label} = {shown} is above the industry benchmark range "
                f"[{low:g}, {high:g}]")
    return None
