"""Order volume forecasting engine.

Conversion chain:
    exposure (daily customers x location factor)
      -> in-store conversion (baseline conversion x category match)
      -> order conversion (base rate x price elasticity effect of the platform subsidy)
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

BASE_ORDER_CONVERSION_RATE = 0.85
MAX_CONVERSION_RATE = 1.0

LOCATION_FACTORS = {
    "transport": 1.20,
    "station": 1.20,
    "commercial": 1.15,
    "business": 1.10,
    "office": 1.10,
    "tourist": 1.10,
    "campus": 1.05,
    "university": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
    "community": 0.95,
}

CATEGORY_DEMAND_WEIGHTS = {
    "drink": 1.10,
    "beverage": 1.10,
    "dessert": 1.05,
    "snack": 1.05,
    "staple": 1.00,
    "rice": 1.00,
    "noodle": 1.00,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = business_circle_type.lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def _category_weight(name: str) -> float:
    lower = name.lower()
    for keyword, weight in CATEGORY_DEMAND_WEIGHTS.items():
        if keyword in lower:
            return weight
    return 1.0


def category_match_score(categories: Dict[str, float], influence_factor: float) -> float:
    """Category match relative to a baseline of 1.0, scaled by the influence factor."""
    positive = {k: max(v, 0.0) for k, v in categories.items()}
    total = sum(positive.values())
    if total <= 0:
        return 0.0
    weighted = sum(ratio * _category_weight(name) for name, ratio in positive.items()) / total
    return weighted * influence_factor


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and related conversion metrics for a project."""
    loc_factor = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc_factor

    match_score = category_match_score(project.categories, project.category_influence_factor)
    in_store_rate = min(project.conversion_rate * match_score, MAX_CONVERSION_RATE)

    # Platform subsidy lowers the customer unit price; price elasticity lifts order conversion.
    subsidy_rate = project.subsidy_rate
    price_multiplier = 1.0 + project.price_elasticity * subsidy_rate
    order_rate = min(BASE_ORDER_CONVERSION_RATE * price_multiplier, MAX_CONVERSION_RATE)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)

    daily_orders = exposure * in_store_rate * order_rate
    fluctuation = build_fluctuation_curves(daily_orders)

    stages: List[Dict[str, Any]] = [
        {"stage_name": "exposure prediction (location factor)",
         "conversion_rate": loc_factor, "sequence": 1},
        {"stage_name": "in-store conversion (category match)",
         "conversion_rate": in_store_rate, "sequence": 2},
        {"stage_name": "order conversion (price sensitivity)",
         "conversion_rate": order_rate, "sequence": 3},
    ]

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": loc_factor,
        "category_match_score": match_score,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "customer_unit_price": customer_unit_price,
        "conversion_stages": stages,
        "fluctuation_curves": fluctuation,
    }
