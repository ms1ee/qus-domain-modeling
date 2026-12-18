"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_order_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0
BASE_IN_STORE_CONVERSION = 0.30
MAX_SUBSIDY_RATE = 0.50
DEFAULT_LOCATION_FACTOR = 1.0

# Benchmark menu structure: share of revenue expected per category family.
CATEGORY_BENCHMARK = {"main": 0.45, "side": 0.20, "beverage": 0.25, "dessert": 0.10}

# Keyword -> exposure multiplier for the business district type.
LOCATION_FACTORS = (
    ("transport", 1.18),
    ("tourist", 1.20),
    ("university", 1.15),
    ("mall", 1.12),
    ("office", 1.10),
    ("commercial", 1.10),
    ("residential", 1.00),
    ("community", 1.00),
)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def location_factor(project: Project) -> float:
    circle = (project.business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in circle:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_shares(categories: Dict[str, float]) -> Dict[str, float]:
    """Aggregate (possibly three-level) category ratios into benchmark families."""
    shares = {key: 0.0 for key in CATEGORY_BENCHMARK}
    for name, ratio in categories.items():
        lname = str(name).lower()
        for key in CATEGORY_BENCHMARK:
            if key in lname:
                shares[key] += float(ratio)
                break
    return shares


def category_match_score(categories: Dict[str, float]) -> float:
    """1.0 = perfect match with the benchmark mix, 0.0 = completely mismatched."""
    shares = category_shares(categories)
    distance = sum(abs(shares[key] - CATEGORY_BENCHMARK[key]) for key in CATEGORY_BENCHMARK)
    return _clamp(1.0 - 0.5 * distance, 0.0, 1.0)


def price_demand_multiplier(subsidy_rate: float, price_elasticity: float) -> float:
    """Constant-elasticity demand response to the subsidised customer price."""
    subsidy = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    return (1.0 - subsidy) ** (-float(price_elasticity))


def simulate_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_factor: float = DEFAULT_CATEGORY_FACTOR,
) -> Dict[str, object]:
    """Forecast daily orders with user-adjustable subsidy, elasticity and category factor."""
    subsidy = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)

    exposure = float(project.daily_customers) * location_factor(project)
    match = category_match_score(project.categories)
    in_store_conversion = _clamp(BASE_IN_STORE_CONVERSION * (0.8 + 0.4 * match), 0.0, 1.0)

    multiplier = price_demand_multiplier(subsidy, price_elasticity)
    order_conversion = _clamp(float(project.conversion_rate) * multiplier, 0.0, 1.0)

    predicted = exposure * in_store_conversion * order_conversion * float(category_factor)
    adjusted_price = float(project.avg_item_price) * (1.0 - subsidy)
    curves = build_order_curves(predicted)

    return {
        "exposure": round(exposure, 4),
        "location_factor": location_factor(project),
        "category_match": round(match, 4),
        "category_shares": category_shares(project.categories),
        "in_store_conversion": round(in_store_conversion, 6),
        "order_conversion_base": float(project.conversion_rate),
        "price_demand_multiplier": round(multiplier, 6),
        "order_conversion": round(order_conversion, 6),
        "category_factor": float(category_factor),
        "subsidy_rate": subsidy,
        "price_elasticity": float(price_elasticity),
        "avg_item_price": float(project.avg_item_price),
        "adjusted_item_price": round(adjusted_price, 4),
        "predicted_daily_orders": float(predicted),
        "weekly_order_curve": curves["weekly_order_curve"],
        "period_orders": curves["period_orders"],
        "period_indices": curves["period_indices"],
    }


def predict_daily_orders(project: Project) -> Dict:
    """Forecast daily orders using the default subsidy (5%), elasticity (1.5) and category factor (1.0)."""
    return simulate_daily_orders(project)
