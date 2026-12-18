"""Three-tier order volume forecasting engine.

exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity via platform subsidy and elasticity).
"""
from __future__ import annotations

from typing import Dict

from ..config import DAYS_PER_MONTH, ORDER_CONVERSION_BASE
from ..core.project_models import Project
from .time_series import build_fluctuation_curve

LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "transport hub": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "university": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
}

CATEGORY_POPULARITY = {
    "combo": 1.12,
    "set": 1.15,
    "main": 1.10,
    "rice": 1.05,
    "noodle": 1.05,
    "drink": 1.00,
    "beverage": 1.00,
    "staple": 1.00,
    "dessert": 0.95,
    "side": 0.95,
    "snack": 0.90,
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, 1.0)


def category_weight(category_name: str) -> float:
    """Popularity weight of a category, matched by keyword in its name."""
    lowered = str(category_name).lower()
    for keyword, weight in CATEGORY_POPULARITY.items():
        if keyword in lowered:
            return weight
    return 1.0


def category_match_score(categories: Dict[str, float]) -> float:
    """Proportion-weighted category popularity score."""
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    return sum(ratio * category_weight(name) for name, ratio in categories.items()) / total


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and related forecast details."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    match_score = category_match_score(project.categories)
    in_store_conversion = clamp(
        project.conversion_rate * match_score * project.category_influence, 0.0, 1.0
    )

    subsidy = clamp(project.platform_subsidy_rate, 0.0, 1.0)
    demand_multiplier = 1.0 + project.price_elasticity * subsidy
    order_conversion = clamp(ORDER_CONVERSION_BASE * demand_multiplier, 0.0, 1.0)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    daily_orders = exposure * in_store_conversion * order_conversion
    curve = build_fluctuation_curve(daily_orders)

    return {
        "location_factor": round(location_factor, 4),
        "exposure": round(exposure, 2),
        "category_match_score": round(match_score, 4),
        "category_influence": project.category_influence,
        "in_store_conversion": round(in_store_conversion, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "demand_multiplier": round(demand_multiplier, 4),
        "order_conversion": round(order_conversion, 4),
        "original_avg_item_price": project.avg_item_price,
        "customer_unit_price": round(customer_unit_price, 4),
        "predicted_daily_orders": round(daily_orders, 4),
        "predicted_monthly_orders": round(daily_orders * DAYS_PER_MONTH, 2),
        "fluctuation_curve": curve,
    }
