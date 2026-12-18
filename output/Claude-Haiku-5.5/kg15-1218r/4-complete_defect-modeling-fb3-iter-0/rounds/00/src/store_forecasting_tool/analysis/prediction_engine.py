"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict

from .time_series import build_time_period_curves

# Location exposure factors by business district type (keyword match)
LOCATION_FACTORS: Dict[str, float] = {
    "tourist": 1.25,
    "commercial": 1.20,
    "university": 1.15,
    "business": 1.10,
    "office": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "suburban": 0.85,
}

BASE_ORDER_CONVERSION = 0.85


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type."""
    key = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in key:
            return factor
    return 1.0


def category_match_factor(project) -> float:
    """Category-match multiplier: proportion-weighted influence factors times the global factor."""
    total = sum(max(r, 0.0) for r in project.categories.values())
    if total <= 0:
        base = 1.0
    else:
        base = sum(
            max(ratio, 0.0) * project.category_influences.get(name, 1.0)
            for name, ratio in project.categories.items()
        ) / total
    return base * project.category_influence_factor


def predict_daily_orders(project) -> Dict[str, Any]:
    """Forecast average daily orders and period fluctuation curves for a project."""
    subsidy = max(0.0, min(0.9, float(project.subsidy_rate)))
    elasticity = float(project.price_elasticity)

    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    match = category_match_factor(project)
    in_store_rate = _clamp01(float(project.conversion_rate) * match)

    # Price elasticity: a subsidy lowers the customer price by `subsidy`, raising demand by elasticity*subsidy
    order_rate = _clamp01(BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy))

    average_daily_orders = exposure * in_store_rate * order_rate
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match_factor": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "customer_unit_price": customer_unit_price,
        "average_daily_orders": average_daily_orders,
        "time_period_curves": build_time_period_curves(average_daily_orders),
    }
