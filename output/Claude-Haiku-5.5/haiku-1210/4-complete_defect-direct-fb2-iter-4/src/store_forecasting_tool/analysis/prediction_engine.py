"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidies).
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_weekly_profile

ORDER_CONVERSION_BASE = 0.55
DEFAULT_CATEGORY_APPEAL = 1.0

CATEGORY_APPEAL = {
    "main": 1.05,
    "meal": 1.05,
    "staple": 1.05,
    "正餐": 1.05,
    "drink": 1.10,
    "beverage": 1.10,
    "饮品": 1.10,
    "combo": 1.08,
    "套餐": 1.08,
    "dessert": 1.00,
    "甜点": 1.00,
    "snack": 0.95,
    "side": 0.95,
    "小吃": 0.95,
}

LOCATION_FACTORS = {
    "transport": 1.20,
    "mall": 1.20,
    "shopping": 1.20,
    "交通": 1.20,
    "商场": 1.20,
    "commercial": 1.15,
    "商业": 1.15,
    "office": 1.10,
    "写字楼": 1.10,
    "tourist": 1.10,
    "scenic": 1.10,
    "景区": 1.10,
    "residential": 1.00,
    "住宅": 1.00,
    "school": 0.95,
    "campus": 0.95,
    "学校": 0.95,
    "community": 0.95,
    "社区": 0.95,
}


def clamp(value: float, low: float, high: float) -> float:
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = str(business_circle_type).strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword.lower() in text:
            return factor
    return 1.0


def category_match_score(categories: Dict[str, float]) -> float:
    """Weighted appeal of the category composition (1.0 when unknown/empty)."""
    positives = {name: ratio for name, ratio in categories.items() if ratio > 0}
    total = sum(positives.values())
    if total <= 0:
        return 1.0
    score = 0.0
    for name, ratio in positives.items():
        appeal = DEFAULT_CATEGORY_APPEAL
        lowered = name.lower()
        for keyword, value in CATEGORY_APPEAL.items():
            if keyword.lower() in lowered:
                appeal = value
                break
        score += ratio * appeal
    return score / total


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and the weekly/holiday fluctuation profile."""
    subsidy = clamp(float(project.platform_subsidy_rate), 0.0, 1.0)
    elasticity = max(float(project.price_elasticity), 0.0)
    influence = max(float(project.category_influence_factor), 0.0)

    # Tier 1: exposure from location factors
    loc_factor = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * loc_factor

    # Tier 2: in-store conversion from category match
    match_score = category_match_score(project.categories)
    in_store_rate = clamp(float(project.conversion_rate) * match_score * influence, 0.0, 1.0)

    # Tier 3: order conversion from price sensitivity
    # A subsidy lowers the customer price by `subsidy`; with elasticity E the
    # demand change is -E * (price change) = +E * subsidy.
    price_change_ratio = -subsidy
    demand_uplift = 1.0 - elasticity * price_change_ratio
    order_conversion = clamp(ORDER_CONVERSION_BASE * demand_uplift, 0.0, 1.0)
    customer_unit_price = float(project.avg_item_price) * (1.0 + price_change_ratio)

    daily_orders = exposure * in_store_rate * order_conversion
    profile = build_weekly_profile(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": loc_factor,
        "in_store_conversion_rate": in_store_rate,
        "category_match_score": match_score,
        "category_influence_factor": influence,
        "order_conversion_rate": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "customer_unit_price": customer_unit_price,
        "period_orders": profile["period_orders"],
        "weekly_seasonal_profile": profile["seasonal_profile"],
        "fluctuation_curve": profile["fluctuation_curve"],
    }
