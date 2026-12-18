"""Three-tier order volume forecasting engine.

exposure (location factor) -> in-store conversion (category match)
-> order conversion (platform subsidy with price elasticity),
then scaled by the category influence factor.
"""

from __future__ import annotations

import math
from typing import Dict

from ..core.project_models import Project
from .demand_curve import build_demand_curves

LOCATION_FACTORS: Dict[str, float] = {
    "tourist": 1.25,
    "commercial": 1.20,
    "transit": 1.20,
    "business": 1.15,
    "office": 1.15,
    "university": 1.10,
    "mixed": 1.10,
    "residential": 1.00,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.70
CATEGORY_MATCH_MIN = 0.85
CATEGORY_MATCH_RANGE = 0.30


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0.85, 1.15] based on menu balance (normalised entropy)."""
    props = [p for p in categories.values() if p > 0]
    total = sum(props)
    if len(props) <= 1 or total <= 0:
        return CATEGORY_MATCH_MIN
    probs = [p / total for p in props]
    entropy = -sum(p * math.log(p) for p in probs)
    evenness = entropy / math.log(len(probs))
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_RANGE * evenness


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a platform subsidy: (price ratio) ** (-elasticity)."""
    price_ratio = 1.0 - subsidy_rate
    if price_ratio <= 0:
        raise ValueError("subsidy_rate must be below 100%")
    return price_ratio ** (-elasticity)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    match = category_match_score(project.categories)
    in_store_rate = min(project.conversion_rate * match, 1.0)
    in_store_visits = exposure * in_store_rate

    price_multiplier = subsidy_demand_multiplier(project.subsidy_rate, project.price_elasticity)
    order_rate = min(BASE_ORDER_CONVERSION * price_multiplier, 1.0)

    average_orders = in_store_visits * order_rate * project.category_influence_factor

    curves = build_demand_curves(average_orders)
    period_orders = {
        curve.period_type: [round(average_orders * v, 2) for v in curve.fluctuation_values]
        for curve in curves
    }

    return {
        "exposure": exposure,
        "location_factor": loc,
        "in_store_conversion_rate": in_store_rate,
        "category_match_score": match,
        "in_store_visits": in_store_visits,
        "order_conversion_rate": order_rate,
        "price_demand_multiplier": price_multiplier,
        "category_influence_factor": project.category_influence_factor,
        "average_daily_orders": average_orders,
        "customer_unit_price": project.avg_item_price * (1.0 - project.subsidy_rate),
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "decomposition_method": curves[0].decomposition_method,
        "demand_curves": [curve.to_dict() for curve in curves],
        "period_daily_orders": period_orders,
    }
