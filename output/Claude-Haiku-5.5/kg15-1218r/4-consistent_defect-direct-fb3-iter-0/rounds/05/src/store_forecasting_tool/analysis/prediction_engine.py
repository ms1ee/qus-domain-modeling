"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_weekly_profile

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "residential": 1.00,
    "school": 1.10,
    "tourist": 1.25,
    "transport hub": 1.30,
    "community": 0.95,
}

# Benchmark category structure of a healthy chain-restaurant menu.
IDEAL_CATEGORY_MIX: Dict[str, float] = {"main": 0.50, "side": 0.30, "beverage": 0.20}
IN_STORE_BASE_FACTOR = 0.80
IN_STORE_MATCH_SPAN = 0.40
BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95
MAX_SUBSIDY_RATE = 0.99


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    return LOCATION_EXPOSURE_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Score in [0, 1] describing how closely the category mix matches the benchmark mix."""
    normalised = {str(k).strip().lower(): float(v) for k, v in categories.items()}
    keys = set(IDEAL_CATEGORY_MIX) | set(normalised)
    difference = sum(
        abs(normalised.get(key, 0.0) - IDEAL_CATEGORY_MIX.get(key, 0.0)) for key in keys
    )
    return _clamp(1.0 - difference / 2.0, 0.0, 1.0)


def effective_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    subsidy = _clamp(project.subsidy_rate, 0.0, MAX_SUBSIDY_RATE)
    return project.avg_item_price * (1.0 - subsidy)


def price_factor(project: Project) -> float:
    """Demand multiplier from the subsidy-driven price drop, using a constant-elasticity model."""
    subsidy = _clamp(project.subsidy_rate, 0.0, MAX_SUBSIDY_RATE)
    return (1.0 - subsidy) ** (-project.price_elasticity)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the weekday/weekend/holiday volume profile."""
    location = location_factor(project.business_circle_type)
    exposure = project.daily_customers * location

    match = category_match_score(project.categories)
    in_store_factor = IN_STORE_BASE_FACTOR + IN_STORE_MATCH_SPAN * match
    in_store_rate = _clamp(project.conversion_rate * in_store_factor, 0.0, 1.0)

    p_factor = price_factor(project)
    order_rate = _clamp(BASE_ORDER_CONVERSION * p_factor, 0.0, MAX_ORDER_CONVERSION)

    daily_orders = exposure * in_store_rate * order_rate * project.category_influence
    profile = build_weekly_profile(daily_orders)

    return {
        "location_factor": location,
        "exposure": exposure,
        "category_match_score": match,
        "in_store_conversion_rate": in_store_rate,
        "price_factor": p_factor,
        "order_conversion_rate": order_rate,
        "effective_price": effective_price(project),
        "category_influence": project.category_influence,
        "predicted_daily_orders": daily_orders,
        "weekly_profile": profile,
    }
