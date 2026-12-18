"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import fluctuation_volumes, weekly_fluctuation_profile

DAYS_PER_MONTH = 30
BASE_ORDER_CONVERSION = 0.85

LOCATION_FACTORS: Dict[str, float] = {
    "core_commercial": 1.25,
    "transport_hub": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "university": 1.10,
    "community": 1.00,
    "suburban": 0.80,
}

CATEGORY_APPEAL: Dict[str, float] = {
    "main_meal": 1.00,
    "combo": 1.10,
    "drink": 1.05,
    "dessert": 1.05,
    "snack": 0.95,
}


def normalize_key(text: str) -> str:
    """Normalise labels for lookup tables."""
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return min(max(value, low), high)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    return LOCATION_FACTORS.get(normalize_key(business_circle_type), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Ratio-weighted category appeal score (1.0 means neutral)."""
    total = sum(max(float(r), 0.0) for r in categories.values())
    if total <= 0:
        return 1.0
    score = sum(
        max(float(r), 0.0) * CATEGORY_APPEAL.get(normalize_key(name), 1.0)
        for name, r in categories.items()
    )
    return score / total


def customer_unit_price(project: Project) -> float:
    """Customer-facing unit price after the platform subsidy."""
    subsidy = _clamp(project.platform_subsidy_rate, 0.0, 0.95)
    return project.avg_item_price * (1.0 - subsidy)


def price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand multiplier: (P_new / P_base) ** (-elasticity)."""
    subsidy = _clamp(subsidy_rate, 0.0, 0.95)
    return (1.0 - subsidy) ** (-max(elasticity, 0.0))


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and the weekday / weekend / holiday fluctuation."""
    factor = location_factor(project.business_circle_type)
    exposure = project.daily_customers * factor

    match_score = category_match_score(project.categories)
    in_store_rate = _clamp(
        project.conversion_rate * match_score * project.category_influence_factor
    )
    in_store_visitors = exposure * in_store_rate

    price_multiplier = price_demand_multiplier(
        project.platform_subsidy_rate, project.price_elasticity
    )
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_multiplier)
    predicted_orders = in_store_visitors * order_conversion

    profile = weekly_fluctuation_profile()
    volumes = fluctuation_volumes(predicted_orders, profile)

    result: Dict[str, Any] = {
        "predicted_daily_orders": predicted_orders,
        "exposure": exposure,
        "location_factor": factor,
        "category_match_score": match_score,
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "price_demand_multiplier": price_multiplier,
        "order_conversion_rate": order_conversion,
        "customer_unit_price": customer_unit_price(project),
        "day_names": profile["day_names"],
        "weekly_curve": profile["weekly_curve"],
    }
    result.update(volumes)
    return result
