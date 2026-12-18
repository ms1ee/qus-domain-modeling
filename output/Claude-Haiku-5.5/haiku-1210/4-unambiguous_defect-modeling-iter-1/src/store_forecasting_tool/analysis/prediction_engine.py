"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..core.project_models import Project
from .volume_fluctuation import compute_volume_fluctuation_curves

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.95

LOCATION_FACTORS: Mapping[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "campus": 1.10,
    "transport_hub": 1.25,
    "tourist": 1.30,
    "residential": 1.00,
    "community": 0.95,
}

CATEGORY_APPEAL: Mapping[str, float] = {
    "main": 1.10,
    "staple": 1.10,
    "set meal": 1.08,
    "combo": 1.08,
    "drink": 1.05,
    "beverage": 1.05,
    "dessert": 1.03,
    "snack": 1.00,
    "side": 0.98,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier from the business district type (1.0 when unknown)."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def exposure_estimate(project: Project) -> float:
    """Tier 1: daily exposed customers adjusted by the location factor."""
    return max(0.0, float(project.daily_customers)) * location_factor(project.business_circle_type)


def category_match_score(categories: Mapping[str, float]) -> float:
    """Weighted category appeal, normalised by the total category proportion."""
    if not categories:
        return 1.0
    total = sum(max(0.0, float(r)) for r in categories.values())
    if total <= 0:
        return 1.0
    weighted = 0.0
    for name, ratio in categories.items():
        appeal = CATEGORY_APPEAL.get(str(name).strip().lower(), 1.0)
        weighted += max(0.0, float(ratio)) * appeal
    return _clamp(weighted / total, 0.8, 1.2)


def in_store_conversion_rate(conversion_rate: float, category_match: float, influence: float) -> float:
    """Tier 2: in-store conversion adjusted by category match and influence factor."""
    return _clamp(float(conversion_rate) * category_match * influence, 0.0, 1.0)


def order_conversion_rate(platform_subsidy_rate: float, price_elasticity: float) -> float:
    """Tier 3: order conversion rising with the price reduction caused by the subsidy.

    Demand multiplier = (1 - subsidy) ** (-elasticity), i.e. a price cut of s% raises
    demand by roughly elasticity * s%.
    """
    multiplier = (1.0 - platform_subsidy_rate) ** (-price_elasticity)
    return _clamp(BASE_ORDER_CONVERSION * multiplier, 0.0, MAX_ORDER_CONVERSION)


def customer_unit_price(avg_item_price: float, platform_subsidy_rate: float) -> float:
    """Unit price seen by the customer after the platform subsidy."""
    return float(avg_item_price) * (1.0 - platform_subsidy_rate)


def simulate_orders(
    project: Project,
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
    price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY,
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Forecast orders with explicit forecast parameters."""
    subsidy = float(platform_subsidy_rate)
    elasticity = float(price_elasticity_coefficient)
    influence = float(category_influence_factor)
    if not 0.0 <= subsidy < 1.0:
        raise ValueError("Platform subsidy rate must be in [0, 1).")
    if elasticity <= 0:
        raise ValueError("Price elasticity coefficient must be greater than 0.")
    if influence <= 0:
        raise ValueError("Category influence factor must be greater than 0.")

    exposure = exposure_estimate(project)
    match = category_match_score(project.categories)
    in_store = in_store_conversion_rate(project.conversion_rate, match, influence)
    order_conv = order_conversion_rate(subsidy, elasticity)
    predicted = exposure * in_store * order_conv

    curves = compute_volume_fluctuation_curves()
    volume_curves = [
        {"periodType": period, "dailyVolumeFactor": factor} for period, factor in curves.items()
    ]
    period_daily_orders = {
        period: round(predicted * factor, 2) for period, factor in curves.items()
    }

    parameters = {
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": influence,
    }

    return {
        "exposure": round(exposure, 2),
        "location_factor": location_factor(project.business_circle_type),
        "category_match_score": round(match, 4),
        "category_influence_factor": influence,
        "in_store_conversion_rate": round(in_store, 4),
        "order_conversion_rate": round(order_conv, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "customer_unit_price": round(customer_unit_price(project.avg_item_price, subsidy), 2),
        "predicted_daily_orders": round(predicted, 2),
        "volume_curves": volume_curves,
        "period_daily_orders": period_daily_orders,
        "forecast_parameters": parameters,
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders with the default forecast parameters."""
    return simulate_orders(project)
