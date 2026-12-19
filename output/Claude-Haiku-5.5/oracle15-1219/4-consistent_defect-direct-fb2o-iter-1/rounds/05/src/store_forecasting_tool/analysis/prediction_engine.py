"""Order volume forecasting engine.

Conversion chain:
    exposure (location factors) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy)
"""

from __future__ import annotations

from ..core.project_models import Project
from .stl import build_fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
REFERENCE_PRICE = 35.0
BASE_ORDER_CONVERSION = 0.85
MIN_CATEGORY_MATCH = 0.6
MAX_CATEGORY_MATCH = 1.0
DEMAND_MULTIPLIER_RANGE = (0.3, 2.0)
IDEAL_CATEGORY_MIX = {"main": 0.5, "side": 0.2, "drink": 0.2, "dessert": 0.1}
LOCATION_FACTORS = {
    "commercial": 1.20,
    "transport hub": 1.30,
    "office": 1.15,
    "university": 1.10,
    "tourist": 1.05,
    "mixed": 1.05,
    "community": 1.00,
    "residential": 0.95,
}
TIER1_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER1_CITY_FACTOR = 1.05


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(project: Project) -> float:
    """Exposure multiplier from business district type and city tier."""
    key = project.business_circle_type.strip().lower()
    factor = LOCATION_FACTORS.get(key, 1.0)
    if project.city.strip().lower() in TIER1_CITIES:
        factor *= TIER1_CITY_FACTOR
    return factor


def category_match_score(categories: dict) -> float:
    """Score how well the menu composition matches the ideal mix (0.6 to 1.0)."""
    total = sum(max(0.0, v) for v in categories.values())
    if total <= 0:
        return MIN_CATEGORY_MATCH
    shares = {k.strip().lower(): max(0.0, v) / total for k, v in categories.items()}
    keys = set(shares) | set(IDEAL_CATEGORY_MIX)
    distance = sum(abs(shares.get(k, 0.0) - IDEAL_CATEGORY_MIX.get(k, 0.0)) for k in keys)
    score = 1.0 - 0.5 * distance
    return _clamp(score, MIN_CATEGORY_MATCH, MAX_CATEGORY_MATCH)


def customer_unit_price(price: float, subsidy_rate: float) -> float:
    """Price paid by the customer after the platform subsidy."""
    return price * (1.0 - subsidy_rate)


def order_conversion_rate(price: float, subsidy_rate: float, price_elasticity: float) -> float:
    """Order conversion driven by the subsidised customer price (constant elasticity)."""
    effective = customer_unit_price(price, subsidy_rate)
    multiplier = (effective / REFERENCE_PRICE) ** (-price_elasticity)
    multiplier = _clamp(multiplier, *DEMAND_MULTIPLIER_RANGE)
    return _clamp(BASE_ORDER_CONVERSION * multiplier, 0.0, 1.0)


def predict_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Predict daily order volume and the weekday/weekend/holiday fluctuation."""
    if not 0.0 <= subsidy_rate <= 0.5:
        raise ValueError("subsidy_rate must be between 0 and 0.5")
    if price_elasticity <= 0:
        raise ValueError("price_elasticity must be positive")
    if category_influence < 0:
        raise ValueError("category_influence must be non-negative")

    loc_factor = location_factor(project)
    exposure = project.daily_customers * loc_factor

    match = category_match_score(project.categories)
    in_store_conv = _clamp(project.conversion_rate * match, 0.0, 1.0)

    order_conv = order_conversion_rate(project.avg_item_price, subsidy_rate, price_elasticity)
    unit_price = customer_unit_price(project.avg_item_price, subsidy_rate)

    base_orders = exposure * in_store_conv * order_conv * category_influence

    curves = build_fluctuation_curves()
    weekday_orders = base_orders * curves["weekday"]
    weekend_orders = base_orders * curves["weekend"]
    holiday_orders = base_orders * curves["holiday"]
    predicted = base_orders * (5 * curves["weekday"] + 2 * curves["weekend"]) / 7.0

    return {
        "exposure": float(exposure),
        "location_factor": float(loc_factor),
        "category_match": float(match),
        "in_store_conversion": float(in_store_conv),
        "order_conversion_rate": float(order_conv),
        "subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(price_elasticity),
        "category_influence": float(category_influence),
        "customer_unit_price": float(unit_price),
        "base_daily_orders": float(base_orders),
        "fluctuation_factors": {
            "weekday": float(curves["weekday"]),
            "weekend": float(curves["weekend"]),
            "holiday": float(curves["holiday"]),
            "daily": {k: float(v) for k, v in curves["day_factors"].items()},
        },
        "daily_orders_by_day_type": {
            "weekday": float(weekday_orders),
            "weekend": float(weekend_orders),
            "holiday": float(holiday_orders),
        },
        "predicted_daily_orders": float(predicted),
    }
