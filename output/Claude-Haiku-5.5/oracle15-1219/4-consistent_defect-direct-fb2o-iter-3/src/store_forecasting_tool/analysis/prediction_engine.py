"""Two-tier order volume forecasting engine.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

import math

from ..core.constants import (
    BASE_ORDER_CONVERSION,
    BUSINESS_CIRCLE_EXPOSURE,
    TIER1_CITIES,
    TIER1_LOCATION_BONUS,
)
from ..core.project_models import Project
from .time_series import build_period_order_curves


def calculate_location_factor(project: Project) -> float:
    """Exposure multiplier from business district type and city tier."""
    circle = project.business_circle_type.strip().lower()
    factor = BUSINESS_CIRCLE_EXPOSURE.get(circle, 1.0)
    if project.city.strip().lower() in TIER1_CITIES:
        factor *= TIER1_LOCATION_BONUS
    return factor


def calculate_category_match(categories: dict, influence: float) -> float:
    """Category match factor: richer, more balanced category mixes convert better."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    diversity = 0.0
    if len(ratios) > 1:
        total = sum(ratios)
        probabilities = [r / total for r in ratios]
        entropy = -sum(p * math.log(p) for p in probabilities)
        diversity = entropy / math.log(len(ratios))
    return (0.9 + 0.2 * diversity) * influence


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related intermediate values."""
    location_factor = calculate_location_factor(project)
    exposure = project.daily_customers * location_factor

    category_match = calculate_category_match(project.categories, project.category_influence)
    in_store_rate = min(1.0, project.conversion_rate * category_match)
    in_store_visitors = exposure * in_store_rate

    effective_price = project.avg_item_price * (1 - project.subsidy_rate)
    order_conversion = min(
        1.0,
        BASE_ORDER_CONVERSION * (1 + project.price_elasticity * project.subsidy_rate),
    )
    daily_orders = in_store_visitors * order_conversion

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_conversion,
        "effective_price": effective_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence": project.category_influence,
        "predicted_daily_orders": daily_orders,
        "period_order_curves": build_period_order_curves(daily_orders),
    }
