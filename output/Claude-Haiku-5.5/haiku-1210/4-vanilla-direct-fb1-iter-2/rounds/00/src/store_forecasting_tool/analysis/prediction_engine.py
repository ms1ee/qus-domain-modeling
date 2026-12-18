"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity), followed by platform subsidy elasticity
and the category influence factor. Time-period curves come from the STL module.
"""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from .time_series import build_period_curves

ORDER_CONVERSION_BASE = 0.6
REFERENCE_PRICE = 35.0
PRICE_SENSITIVITY_EXPONENT = 0.5
PRICE_FACTOR_BOUNDS = (0.6, 1.4)
MAX_SUBSIDY_RATE = 0.5

LOCATION_FACTORS: dict[str, float] = {
    "transport hub": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "campus": 0.95,
}

CATEGORY_APPEAL: dict[str, float] = {
    "set": 1.10,
    "combo": 1.10,
    "staple": 1.00,
    "main": 1.00,
    "drink": 1.05,
    "beverage": 1.05,
    "dessert": 0.95,
    "snack": 0.90,
}


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def _lookup(table: dict[str, float], name: Any, default: float) -> float:
    key = str(name or "").strip().lower()
    if key in table:
        return table[key]
    for known, value in table.items():
        if known in key:
            return value
    return default


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    return _lookup(LOCATION_FACTORS, business_circle_type, 1.0)


def category_match_score(categories: dict[str, float]) -> float:
    """Weighted appeal of the category composition (1.0 for a neutral mix)."""
    total = sum(max(0.0, float(ratio)) for ratio in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(0.0, float(ratio)) * _lookup(CATEGORY_APPEAL, name, 1.0)
        for name, ratio in categories.items()
    )
    return weighted / total


def predict_daily_orders(project: Project) -> dict:
    """Forecast the average daily order volume and supporting intermediate values."""
    subsidy_rate = clamp(float(project.platform_subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    elasticity = max(float(project.price_elasticity), 0.0)
    category_factor = max(float(project.category_influence_factor), 0.0)
    price = float(project.avg_item_price)

    loc_factor = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * loc_factor

    match = category_match_score(project.categories or {})
    in_store_conversion = clamp(float(project.conversion_rate), 0.0, 1.0) * match

    if price > 0:
        price_factor = clamp(
            (REFERENCE_PRICE / price) ** PRICE_SENSITIVITY_EXPONENT,
            *PRICE_FACTOR_BOUNDS,
        )
    else:
        price_factor = 1.0
    order_conversion = clamp(ORDER_CONVERSION_BASE * price_factor, 0.0, 1.0)

    subsidy_multiplier = 1.0 + elasticity * subsidy_rate
    customer_unit_price = price * (1.0 - subsidy_rate)

    daily_orders = (
        exposure
        * in_store_conversion
        * order_conversion
        * subsidy_multiplier
        * category_factor
    )
    daily_orders = max(daily_orders, 0.0)
    curves = build_period_curves(daily_orders)

    return {
        "exposure": round(exposure, 4),
        "location_factor": loc_factor,
        "category_match": round(match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "order_conversion": round(order_conversion, 4),
        "price_factor": round(price_factor, 4),
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_multiplier": round(subsidy_multiplier, 4),
        "customer_unit_price": round(customer_unit_price, 2),
        "category_influence_factor": category_factor,
        "predicted_daily_orders": round(daily_orders, 2),
        "period_orders": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "holiday_uplift": curves["holiday_uplift"],
        "weekly_curve": curves["weekly_curve"],
    }
