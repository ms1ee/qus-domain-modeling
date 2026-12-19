"""Three-tier order volume forecasting engine.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_weekly_curves

BASE_IN_STORE_RATE = 0.6

BUSINESS_CIRCLE_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "transport": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "mixed": 1.05,
    "community": 0.98,
    "residential": 1.00,
    "school": 0.95,
}

CITY_TIER_FACTORS: Dict[str, float] = {
    "beijing": 1.10,
    "shanghai": 1.10,
    "guangzhou": 1.08,
    "shenzhen": 1.08,
    "hangzhou": 1.05,
    "chengdu": 1.05,
    "wuhan": 1.04,
    "nanjing": 1.04,
}

CATEGORY_APPEAL: Dict[str, float] = {
    "meal": 1.10,
    "staple": 1.10,
    "set": 1.05,
    "drink": 1.00,
    "beverage": 1.00,
    "dessert": 1.00,
    "snack": 0.95,
    "side": 0.90,
}


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def location_factor(project: Project) -> float:
    """Exposure multiplier from business district type and city tier."""
    circle = BUSINESS_CIRCLE_FACTORS.get(project.business_circle_type.strip().lower(), 1.0)
    city = CITY_TIER_FACTORS.get(project.city.strip().lower(), 1.0)
    return circle * city


def category_match(project: Project) -> float:
    """Weighted category appeal score (1.0 means a neutral category mix)."""
    score = 0.0
    for name, ratio in project.normalized_categories().items():
        score += ratio * CATEGORY_APPEAL.get(name.strip().lower(), 1.0)
    return score


def price_demand_factor(project: Project) -> float:
    """Demand multiplier from the platform subsidy via the price elasticity model.

    The subsidy lowers the customer unit price by ``subsidy_rate``; with
    elasticity ``e`` demand changes by ``e * subsidy_rate``.
    """
    return 1.0 + project.price_elasticity * project.platform_subsidy_rate


def effective_unit_price(project: Project) -> float:
    """Average unit price after the platform subsidy discount."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def predict_daily_orders(project: Project) -> dict:
    """Predict daily orders and the weekday/weekend/holiday fluctuation curves."""
    loc = location_factor(project)
    exposure = project.daily_customers * loc
    cat_match = category_match(project)
    in_store = _clip(BASE_IN_STORE_RATE * cat_match * project.category_influence_factor)
    pdf = price_demand_factor(project)
    order_conv = _clip(project.conversion_rate * pdf)
    daily_orders = exposure * in_store * order_conv

    curves = build_weekly_curves(daily_orders)

    return {
        "location_factor": float(loc),
        "exposure": float(exposure),
        "category_match": float(cat_match),
        "in_store_conversion": float(in_store),
        "order_conversion": float(order_conv),
        "platform_subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "price_demand_factor": float(pdf),
        "category_influence_factor": float(project.category_influence_factor),
        "effective_unit_price": float(effective_unit_price(project)),
        "daily_orders": float(daily_orders),
        "day_names": curves["day_names"],
        "weekday_curve": [float(v) for v in curves["weekday_curve"]],
        "period_orders": {k: float(v) for k, v in curves["period_orders"].items()},
    }
