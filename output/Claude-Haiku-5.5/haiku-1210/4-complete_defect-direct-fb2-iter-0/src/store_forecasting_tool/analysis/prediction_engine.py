"""Three-tier order volume forecasting.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).

    exposure          = daily_customers * location_factor
    in_store_rate     = BASE_IN_STORE_RATE * category_match   (capped at 1)
    order_rate        = conversion_rate * (1 + elasticity * subsidy_rate)  (capped at 1)
    daily_orders      = exposure * in_store_rate * order_rate

A platform subsidy lowers the customer unit price by ``subsidy_rate``; with a
price elasticity coefficient the demand change is ``elasticity * subsidy_rate``.
"""
from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_IN_STORE_RATE = 0.35
MAX_SUBSIDY_RATE = 0.5
CATEGORY_MATCH_BOUNDS = (0.5, 1.5)

LOCATION_FACTORS: Dict[str, float] = {
    "transport hub": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "university": 1.05,
    "mixed": 1.05,
    "residential": 0.95,
}
TIER_ONE_CITY_KEYWORDS = ("beijing", "shanghai", "guangzhou", "shenzhen", "北京", "上海", "广州", "深圳")
TIER_ONE_CITY_FACTOR = 1.10

CATEGORY_APPEAL: Dict[str, float] = {
    "main": 1.10,
    "staple": 1.05,
    "drink": 1.05,
    "snack": 1.00,
    "dessert": 1.00,
    "side": 0.95,
    "other": 0.90,
}


def location_factor(project: Project) -> float:
    """Exposure multiplier from business district type and city tier."""
    circle = str(project.business_circle_type or "").strip().lower()
    factor = 1.0
    for key, value in LOCATION_FACTORS.items():
        if key in circle:
            factor = value
            break
    city = str(project.city or "").strip().lower()
    if any(keyword in city for keyword in TIER_ONE_CITY_KEYWORDS):
        factor *= TIER_ONE_CITY_FACTOR
    return factor


def _category_appeal(name: str) -> float:
    lowered = str(name).strip().lower()
    for key, value in CATEGORY_APPEAL.items():
        if key in lowered:
            return value
    return 1.0


def category_match_score(categories: Dict[str, float], influence_factor: float = 1.0) -> float:
    """Ratio-weighted category appeal, scaled by the category influence factor."""
    total = sum(max(0.0, float(r)) for r in categories.values())
    if total <= 0:
        base = 1.0
    else:
        base = sum(max(0.0, float(r)) * _category_appeal(n) for n, r in categories.items()) / total
    low, high = CATEGORY_MATCH_BOUNDS
    return min(high, max(low, base * float(influence_factor)))


def model_params_from_results(results: Dict[str, Any]) -> Dict[str, float]:
    """Extract the model parameters stored in a prediction or analysis result."""
    return {
        "subsidy_rate": float(results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
        "price_elasticity": float(results.get("price_elasticity", DEFAULT_PRICE_ELASTICITY)),
        "category_influence_factor": float(
            results.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        ),
    }


def predict_daily_orders(project: Project,
                         subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
                         price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
                         category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR) -> Dict[str, Any]:
    """Predict average daily orders and the day-type fluctuation curves.

    Returns a dict with (among others) the keys "predicted_daily_orders",
    "subsidized_unit_price", "subsidy_rate", "price_elasticity",
    "category_influence_factor", "daily_orders_fluctuation".
    """
    subsidy = min(max(float(subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    elasticity = float(price_elasticity)
    influence = float(category_influence_factor)

    loc = location_factor(project)
    exposure = float(project.daily_customers) * loc

    category_match = category_match_score(project.categories, influence)
    in_store_rate = min(1.0, BASE_IN_STORE_RATE * category_match)

    price_uplift = 1.0 + elasticity * subsidy
    order_rate = min(1.0, float(project.conversion_rate) * price_uplift)

    daily_orders = exposure * in_store_rate * order_rate
    unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": loc,
        "category_match": category_match,
        "category_influence_factor": influence,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "price_uplift_factor": price_uplift,
        "subsidized_unit_price": unit_price,
        "daily_orders_fluctuation": fluctuation_curves(daily_orders),
    }
