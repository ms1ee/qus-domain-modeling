"""Two-tier order volume prediction engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_demand_curves

LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "tourist": 1.25,
    "transit": 1.18,
    "office": 1.15,
    "university": 1.10,
    "mixed": 1.08,
    "residential": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0

CATEGORY_MATCH_WEIGHTS = {
    "main": 1.00,
    "staple": 1.00,
    "snack": 0.95,
    "beverage": 1.05,
    "dessert": 1.02,
    "combo": 1.08,
    "side": 0.96,
}

ORDER_BASE_CONVERSION = 0.80


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    key = business_circle_type.strip().lower()
    if key in LOCATION_EXPOSURE_FACTORS:
        return LOCATION_EXPOSURE_FACTORS[key]
    for name, factor in LOCATION_EXPOSURE_FACTORS.items():
        if name in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Share-weighted category match score (1.0 = neutral)."""
    total = sum(max(share, 0.0) for share in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(share, 0.0) * CATEGORY_MATCH_WEIGHTS.get(name.strip().lower(), 1.0)
        for name, share in categories.items()
    )
    return weighted / total


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and period-specific demand curves.

    The subsidy effect follows a constant-elasticity model:
    demand multiplier = (1 - subsidy_rate) ** (-price_elasticity).
    """
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = calculate_category_match(project.categories)
    in_store_conversion = _clamp(project.conversion_rate * category_match, 0.0, 1.0)

    subsidy_rate = _clamp(project.platform_subsidy_rate, 0.0, 0.99)
    subsidy_uplift = (1.0 - subsidy_rate) ** (-project.price_elasticity)
    order_conversion = _clamp(ORDER_BASE_CONVERSION * subsidy_uplift, 0.0, 1.0)

    category_factor = max(project.category_influence_factor, 0.0)
    predicted_orders = exposure * in_store_conversion * order_conversion * category_factor

    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    period_curves = build_demand_curves(predicted_orders)

    return {
        "predicted_daily_orders": float(predicted_orders),
        "exposure": float(exposure),
        "location_factor": float(location_factor),
        "category_match": float(category_match),
        "in_store_conversion": float(in_store_conversion),
        "order_conversion": float(order_conversion),
        "platform_subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "subsidy_uplift": float(subsidy_uplift),
        "category_influence_factor": float(category_factor),
        "customer_unit_price": float(customer_unit_price),
        "period_curves": period_curves,
    }
