"""Order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
Daily orders = exposure * in_store_conversion * order_conversion
             = daily_customers * location * category_match * category_influence * subsidy_multiplier
"""
from __future__ import annotations

from ..core.project_models import Project
from .time_series import hourly_shares, weekly_day_factors

BASE_IN_STORE_CONVERSION = 0.6

LOCATION_FACTORS = {
    "tourist": 1.12,
    "commercial": 1.10,
    "transport": 1.06,
    "office": 1.08,
    "university": 1.05,
    "residential": 1.00,
    "community": 0.97,
}


def location_factor(business_circle_type: str) -> float:
    text = (business_circle_type or "").lower()
    for key, factor in LOCATION_FACTORS.items():
        if key in text:
            return factor
    return 1.0


def category_match_score(categories: dict) -> float:
    """1.0 for a perfectly balanced structure, down to 0.75 for a fully concentrated one."""
    if not categories:
        return 0.75
    n = len(categories)
    total = sum(categories.values()) or 1.0
    if n == 1:
        return 0.75
    ideal = 1.0 / n
    deviation = sum(abs(v / total - ideal) for v in categories.values()) / 2.0
    max_deviation = 1.0 - ideal
    return 1.0 - 0.25 * (deviation / max_deviation)


def subsidy_multiplier(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand multiplier from a subsidy-induced price cut: 1 + elasticity * subsidy."""
    return 1.0 + price_elasticity * subsidy_rate


def predict_daily_orders(project: Project) -> dict:
    if project.conversion_rate <= 0:
        raise ValueError("conversion_rate must be positive")

    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers / project.conversion_rate * loc

    match = category_match_score(project.categories)
    in_store = min(1.0, max(0.0, BASE_IN_STORE_CONVERSION * match * project.category_influence))

    sub_mult = subsidy_multiplier(project.subsidy_rate, project.price_elasticity)
    order_conv = min(1.0, max(0.0, project.conversion_rate / BASE_IN_STORE_CONVERSION * sub_mult))

    daily_orders = exposure * in_store * order_conv
    unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    factors = weekly_day_factors()
    day_type_factors = {
        "weekday": factors["weekday"],
        "weekend": factors["weekend"],
        "holiday": factors["holiday"],
    }
    day_type_orders = {k: daily_orders * v for k, v in day_type_factors.items()}
    shares = hourly_shares()
    hourly_curves = {
        k: {hour: orders * share for hour, share in shares.items()}
        for k, orders in day_type_orders.items()
    }
    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match": match,
        "in_store_conversion": in_store,
        "subsidy_multiplier": sub_mult,
        "order_conversion": order_conv,
        "customer_unit_price": unit_price,
        "predicted_daily_orders": daily_orders,
        "day_type_factors": day_type_factors,
        "day_type_daily_orders": day_type_orders,
        "hourly_curves": hourly_curves,
        "weekly_seasonal_factors": factors["daily"],
    }
