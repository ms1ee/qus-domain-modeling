"""Order volume forecasting engine.

Conversion chain:
    exposure (daily customers x location factor)
    -> in-store conversion (conversion rate x category match x category influence)
    -> order conversion (base order rate adjusted by platform subsidy and price elasticity)
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .stl import DECOMPOSITION_METHOD, build_order_volume_curves

BASE_ORDER_CONVERSION = 0.6
MAX_ORDER_CONVERSION = 0.95

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "residential": 0.90,
    "campus": 1.00,
    "tourist": 1.10,
    "transport hub": 1.25,
    "mixed": 1.05,
}

CATEGORY_APPEAL: Dict[str, float] = {
    "main meal": 1.00,
    "set meal": 1.05,
    "snack": 0.90,
    "drink": 0.85,
    "dessert": 0.95,
    "breakfast": 0.90,
}


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Proportion-weighted category appeal (1.0 when unknown)."""
    positive = {name: ratio for name, ratio in categories.items() if ratio > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    score = sum(ratio * CATEGORY_APPEAL.get(name.strip().lower(), 1.0)
                for name, ratio in positive.items())
    return score / total


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders, customer unit price and order volume curves."""
    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)

    loc_factor = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc_factor

    match_score = category_match_score(project.categories)
    in_store_rate = _clamp(
        float(project.conversion_rate) * match_score * float(project.category_influence_factor),
        0.0,
        1.0,
    )

    order_conversion = _clamp(
        BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy),
        0.0,
        MAX_ORDER_CONVERSION,
    )

    average_daily_orders = exposure * in_store_rate * order_conversion
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    return {
        "location_factor": loc_factor,
        "exposure": exposure,
        "category_match_score": match_score,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_conversion,
        "average_daily_orders": average_daily_orders,
        "base_item_price": float(project.avg_item_price),
        "customer_unit_price": customer_unit_price,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": float(project.category_influence_factor),
        "volume_curves": build_order_volume_curves(average_daily_orders),
        "decomposition_method": DECOMPOSITION_METHOD,
    }
