"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Tuple

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)
from .time_series import build_period_volume_curves

BASE_EXPOSURE_RATE = 0.55
DEFAULT_LOCATION_FACTOR = 0.85
LOCATION_EXPOSURE_FACTORS: Mapping[str, float] = {
    "cbd": 1.00,
    "transport hub": 1.00,
    "shopping mall": 0.98,
    "commercial": 0.95,
    "office": 0.92,
    "university": 0.90,
    "hospital": 0.88,
    "scenic area": 0.85,
    "community": 0.80,
    "residential": 0.78,
}

DEFAULT_CATEGORY_MATCH = 0.85
CATEGORY_MATCH_SCORES: Mapping[str, float] = {
    "staple": 0.95,
    "main": 0.95,
    "set meal": 0.95,
    "rice": 0.95,
    "combo": 0.92,
    "noodle": 0.93,
    "drink": 0.90,
    "beverage": 0.90,
    "dessert": 0.88,
    "snack": 0.85,
    "side": 0.85,
}

BASE_ORDER_CONVERSION = 0.80
MAX_RATE = 1.0


def _lookup(table: Mapping[str, float], key: str, default: float) -> float:
    text = str(key).strip().lower()
    if text in table:
        return table[text]
    for known, value in table.items():
        if known in text:
            return value
    return default


def estimate_exposure_rate(project: Any) -> Tuple[float, float]:
    """Exposure prediction from location factors. Returns (exposure_rate, location_factor)."""
    location_factor = _lookup(LOCATION_EXPOSURE_FACTORS, project.business_circle_type, DEFAULT_LOCATION_FACTOR)
    exposure = min(MAX_RATE, BASE_EXPOSURE_RATE * location_factor)
    return exposure, location_factor


def estimate_category_match(categories: Mapping[str, float]) -> float:
    """Category match score: proportion-weighted match of the category mix."""
    total = sum(categories.values())
    if total <= 0:
        return DEFAULT_CATEGORY_MATCH
    score = sum(ratio * _lookup(CATEGORY_MATCH_SCORES, name, DEFAULT_CATEGORY_MATCH)
                for name, ratio in categories.items())
    return score / total


def estimate_order_conversion(avg_price: float, subsidy_rate: float, elasticity: float) -> Tuple[float, float, float]:
    """Order conversion rate adjusted by platform subsidy through price elasticity.

    Returns (order_conversion_rate, customer_unit_price, demand_multiplier).
    A subsidy lowers the customer unit price by ``subsidy_rate``; with elasticity e the demand
    response is +e * subsidy_rate (price elasticity model).
    """
    customer_price = avg_price * (1.0 - subsidy_rate)
    demand_multiplier = 1.0 + elasticity * subsidy_rate
    order_conversion = min(MAX_RATE, BASE_ORDER_CONVERSION * demand_multiplier)
    return order_conversion, customer_price, demand_multiplier


def predict_daily_orders(project: Any) -> Dict[str, Any]:
    """Predict average daily orders and period-specific volume curves for a project."""
    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY))
    influence = float(getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE))

    exposure_rate, location_factor = estimate_exposure_rate(project)
    category_match = estimate_category_match(project.categories)
    in_store_rate = min(MAX_RATE, project.conversion_rate * category_match)
    order_conversion, customer_price, demand_multiplier = estimate_order_conversion(
        project.avg_item_price, subsidy, elasticity
    )

    exposed_customers = project.daily_customers * exposure_rate
    in_store_customers = exposed_customers * in_store_rate
    base_orders = in_store_customers * order_conversion
    average_daily_orders = base_orders * influence

    curves = build_period_volume_curves(average_daily_orders)

    return {
        "location_factor": location_factor,
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "category_match_score": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "demand_multiplier": demand_multiplier,
        "category_influence_factor": influence,
        "customer_unit_price": customer_price,
        "average_daily_orders": average_daily_orders,
        "volume_curves": {curve.period_type: list(curve.daily_order_volumes) for curve in curves},
    }
