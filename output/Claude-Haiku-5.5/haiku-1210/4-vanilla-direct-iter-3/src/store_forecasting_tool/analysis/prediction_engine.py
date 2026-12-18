"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

import math
from typing import Dict, Tuple

from ..core.project_models import Project, normalize_categories
from .time_series import build_fluctuation_curves

LOCATION_FACTORS: Dict[str, float] = {
    "office": 1.10,
    "residential": 1.00,
    "university": 1.15,
    "tourist": 1.20,
    "mall": 1.10,
    "street": 0.95,
    "transport_hub": 1.15,
    "community": 1.00,
}
BASE_IN_STORE_CONVERSION: float = 0.60
MAX_SUBSIDY_RATE: float = 0.90


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier from the business district type."""
    key = (business_circle_type or "").strip().lower().replace(" ", "_")
    return LOCATION_FACTORS.get(key, 1.0)


def estimate_exposure(project: Project) -> float:
    """Exposed potential customers per day after the location factor."""
    return max(float(project.daily_customers), 0.0) * location_factor(
        project.business_circle_type
    )


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match multiplier in [0.85, 1.15] based on menu diversity (normalized entropy)."""
    shares = normalize_categories(categories)
    count = len(shares)
    if count <= 1:
        diversity = 0.0
    else:
        entropy = -sum(p * math.log(p) for p in shares.values() if p > 0)
        diversity = entropy / math.log(count)
    return 0.85 + 0.30 * diversity


def estimate_in_store_conversion(project: Project) -> float:
    """Share of exposed customers who enter the store."""
    match = category_match_score(project.categories)
    return _clamp(
        BASE_IN_STORE_CONVERSION * match * float(project.category_influence_factor),
        0.0,
        1.0,
    )


def subsidy_effect(avg_price: float, subsidy_rate: float, elasticity: float) -> Tuple[float, float]:
    """Customer unit price after subsidy and the demand multiplier.

    Customer price = price * (1 - subsidy). Demand multiplier follows a constant
    elasticity model: (1 - subsidy) ** (-elasticity).
    """
    rate = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    customer_price = float(avg_price) * (1.0 - rate)
    if rate <= 0:
        multiplier = 1.0
    else:
        multiplier = (1.0 - rate) ** (-max(float(elasticity), 0.0))
    return customer_price, multiplier


def estimate_order_conversion(project: Project, demand_multiplier: float) -> float:
    """Share of in-store customers who place an order."""
    return _clamp(float(project.conversion_rate) * demand_multiplier, 0.0, 1.0)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related demand indicators."""
    exposure = estimate_exposure(project)
    match = category_match_score(project.categories)
    in_store = estimate_in_store_conversion(project)

    rate = _clamp(float(project.platform_subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    elasticity = max(float(project.price_elasticity), 0.0)
    customer_price, demand_multiplier = subsidy_effect(
        project.avg_item_price, rate, elasticity
    )
    order_conv = estimate_order_conversion(project, demand_multiplier)

    orders = exposure * in_store * order_conv
    fluctuation = build_fluctuation_curves(orders)

    return {
        "exposure": round(exposure, 2),
        "location_factor": location_factor(project.business_circle_type),
        "category_match": round(match, 4),
        "in_store_conversion": round(in_store, 4),
        "subsidy_rate": round(rate, 4),
        "price_elasticity": round(elasticity, 4),
        "customer_unit_price": round(customer_price, 2),
        "demand_multiplier": round(demand_multiplier, 4),
        "order_conversion": round(order_conv, 4),
        "predicted_daily_orders": round(orders, 2),
        "weekday_orders": fluctuation["weekday_orders"],
        "weekend_orders": fluctuation["weekend_orders"],
        "holiday_orders": fluctuation["holiday_orders"],
        "fluctuation_curves": fluctuation,
    }
