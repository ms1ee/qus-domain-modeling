"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factors)
    -> in-store conversion rate (category match)
    -> order conversion rate (price sensitivity and platform subsidy elasticity).
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_period_volumes

BASE_ORDER_CONVERSION = 0.65
REFERENCE_ITEM_PRICE = 30.0
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS = {
    "transport hub": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "business": 1.15,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 0.95,
    "suburb": 0.85,
}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    text = str(business_circle_type).strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def exposure_prediction(project: Project) -> float:
    """Tier 1: daily exposure of the store to potential customers."""
    return float(project.daily_customers) * location_factor(project.business_circle_type)


def category_match_factor(project: Project) -> float:
    """Category match: proportion-weighted category influence factor."""
    categories = project.categories or {}
    total = sum(categories.values())
    if total <= 0:
        weighted = 1.0
    else:
        weighted = sum(
            ratio * project.category_influence_factors.get(name, 1.0)
            for name, ratio in categories.items()
        ) / total
    return weighted * float(project.category_influence_factor)


def in_store_conversion_rate(project: Project) -> float:
    """Tier 2: share of exposed customers who come into the store."""
    return _clamp(float(project.conversion_rate) * category_match_factor(project), 0.0, 1.0)


def price_sensitivity_factor(item_price: float) -> float:
    if item_price <= 0:
        return 1.0
    return _clamp(REFERENCE_ITEM_PRICE / item_price, 0.7, 1.2)


def subsidy_demand_uplift(project: Project) -> float:
    """Price elasticity model: %change in quantity = elasticity * %change in price.

    The platform subsidy lowers the customer unit price by subsidy_rate, so the
    demand change is elasticity * subsidy_rate.
    """
    return float(project.price_elasticity) * float(project.platform_subsidy_rate)


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))


def order_conversion_rate(project: Project) -> float:
    """Tier 3: share of in-store customers who place an order."""
    base = BASE_ORDER_CONVERSION * price_sensitivity_factor(float(project.avg_item_price))
    return _clamp(base * (1.0 + subsidy_demand_uplift(project)), 0.0, 1.0)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and fluctuation curves for the project."""
    exposure = exposure_prediction(project)
    in_store_rate = in_store_conversion_rate(project)
    in_store_visitors = exposure * in_store_rate
    order_rate = order_conversion_rate(project)
    predicted_orders = in_store_visitors * order_rate
    periods = build_period_volumes(predicted_orders)

    result: Dict[str, object] = {
        "exposure_prediction": exposure,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted_orders,
        "location_factor": location_factor(project.business_circle_type),
        "category_match_factor": category_match_factor(project),
        "platform_subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "demand_uplift_from_subsidy": subsidy_demand_uplift(project),
        "effective_unit_price": effective_unit_price(project),
        "time_period_volumes": periods,
    }
    return result
