"""Three-tier order volume forecasting engine.

exposure prediction (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity and platform subsidy lift).
"""
from __future__ import annotations

from ..core.project_models import Project
from .time_series import weekly_fluctuation_curve

LOCATION_FACTORS: dict[str, float] = {
    "commercial district": 1.20,
    "transport hub": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "mixed-use": 1.10,
    "university": 1.05,
    "residential": 1.00,
    "community": 0.95,
}

CATEGORY_DEMAND_INDEX: dict[str, float] = {
    "main": 1.10,
    "main dishes": 1.10,
    "combo": 1.15,
    "staple": 1.05,
    "drink": 1.05,
    "drinks": 1.05,
    "dessert": 0.95,
    "snack": 0.90,
    "side": 0.90,
    "sides": 0.90,
}

BASE_ORDER_CONVERSION = 0.60
BENCHMARK_PRICE = 40.0
PRICE_SENSITIVITY_EXPONENT = 0.3


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_factor(categories: dict[str, float], category_influence: float) -> float:
    """Category match multiplier: weighted demand index times the user's category influence factor."""
    total = sum(max(0.0, r) for r in categories.values())
    if total <= 0:
        index = 1.0
    else:
        index = sum(
            max(0.0, ratio) * CATEGORY_DEMAND_INDEX.get(name.strip().lower(), 1.0)
            for name, ratio in categories.items()
        ) / total
    return _clamp(index * category_influence, 0.5, 1.5)


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily orders and customer unit price for a project.

    Returns a dict containing (among others): ``daily_orders`` (average daily orders),
    ``customer_unit_price`` (list price after platform subsidy), ``weekday_orders``,
    ``weekend_orders``, ``holiday_orders``, ``weekly_curve`` and ``weekly_labels``.
    """
    loc = location_factor(project.business_circle_type)
    exposed = project.daily_customers * loc

    cat = category_factor(project.categories, project.category_influence)
    in_store_conversion = _clamp(project.conversion_rate * cat, 0.0, 1.0)
    visits = exposed * in_store_conversion

    list_price = max(project.avg_item_price, 0.01)
    subsidy_lift = 1.0 + project.price_elasticity * project.subsidy_rate
    price_index = (BENCHMARK_PRICE / list_price) ** PRICE_SENSITIVITY_EXPONENT
    order_conversion = _clamp(BASE_ORDER_CONVERSION * subsidy_lift * price_index, 0.0, 1.0)

    daily_orders = visits * order_conversion
    customer_unit_price = list_price * (1.0 - project.subsidy_rate)

    fluctuation = weekly_fluctuation_curve(daily_orders)

    return {
        "location_factor": loc,
        "exposed_customers": exposed,
        "category_factor": cat,
        "in_store_conversion": in_store_conversion,
        "visits_per_day": visits,
        "order_conversion": order_conversion,
        "list_price": list_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence": project.category_influence,
        "customer_unit_price": customer_unit_price,
        "daily_orders": daily_orders,
        "weekday_orders": fluctuation["weekday"],
        "weekend_orders": fluctuation["weekend"],
        "holiday_orders": fluctuation["holiday"],
        "weekly_labels": fluctuation["labels"],
        "weekly_curve": fluctuation["curve"],
    }
