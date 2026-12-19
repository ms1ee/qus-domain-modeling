"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from ..core.settings import get_settings
from .time_series import build_order_fluctuation_curves

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.25,
    "transport_hub": 1.20,
    "business_district": 1.20,
    "office": 1.15,
    "campus": 1.10,
    "tourist": 1.10,
    "residential": 1.00,
    "community": 0.95,
    "suburban": 0.80,
    "other": 0.90,
}
DEFAULT_LOCATION_FACTOR = 0.90

CATEGORY_APPEAL: Dict[str, float] = {
    "main": 1.0,
    "meal": 1.0,
    "staple": 1.0,
    "drink": 0.9,
    "beverage": 0.9,
    "dessert": 0.85,
    "snack": 0.8,
    "side": 0.8,
    "sauce": 0.6,
}
DEFAULT_CATEGORY_APPEAL = 0.6
BASE_INSTORE_RATE = 0.55
MIN_CATEGORY_MATCH = 0.30


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def normalize_key(text: str) -> str:
    """Normalise a label for lookup (lower case, underscores)."""
    return str(text).strip().lower().replace("-", "_").replace(" ", "_")


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business circle type."""
    key = normalize_key(business_circle_type)
    if key in LOCATION_FACTORS:
        return LOCATION_FACTORS[key]
    for name, value in LOCATION_FACTORS.items():
        if name in key:
            return value
    return DEFAULT_LOCATION_FACTOR


def category_appeal(name: str) -> float:
    """Appeal of a category to in-store customers."""
    key = normalize_key(name)
    for token, value in CATEGORY_APPEAL.items():
        if token in key:
            return value
    return DEFAULT_CATEGORY_APPEAL


def category_match_score(categories: Dict[str, float]) -> float:
    """Ratio-weighted category appeal, clamped to [MIN_CATEGORY_MATCH, 1]."""
    weights = {name: max(0.0, float(ratio)) for name, ratio in categories.items()}
    total = sum(weights.values())
    if total <= 0:
        return MIN_CATEGORY_MATCH
    score = sum(weight * category_appeal(name) for name, weight in weights.items()) / total
    return _clamp(score, MIN_CATEGORY_MATCH, 1.0)


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand multiplier for a price reduction.

    price ratio = 1 - subsidy_rate; multiplier = price_ratio ** (-elasticity).
    """
    price_ratio = 1.0 - subsidy_rate
    if price_ratio <= 0:
        raise ValueError("subsidy_rate must be below 1")
    return price_ratio ** (-elasticity)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and the fluctuation curves for a project."""
    settings = get_settings()

    loc_factor = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc_factor

    cat_match = category_match_score(project.categories)
    instore_rate = _clamp(BASE_INSTORE_RATE * cat_match * settings.category_influence, 0.0, 1.0)
    in_store_visitors = exposure * instore_rate

    demand_mult = subsidy_demand_multiplier(settings.subsidy_rate, settings.price_elasticity)
    order_conversion = _clamp(float(project.conversion_rate) * demand_mult, 0.0, 1.0)

    predicted_orders = in_store_visitors * order_conversion
    customer_unit_price = float(project.avg_item_price) * (1.0 - settings.subsidy_rate)

    fluctuation = build_order_fluctuation_curves(predicted_orders)

    return {
        "location_factor": loc_factor,
        "exposure": exposure,
        "category_match": cat_match,
        "category_influence": settings.category_influence,
        "instore_conversion_rate": instore_rate,
        "in_store_visitors": in_store_visitors,
        "subsidy_rate": settings.subsidy_rate,
        "price_elasticity": settings.price_elasticity,
        "subsidy_demand_multiplier": demand_mult,
        "order_conversion_rate": order_conversion,
        "predicted_daily_orders": predicted_orders,
        "customer_unit_price": customer_unit_price,
        "fluctuation": fluctuation,
    }
