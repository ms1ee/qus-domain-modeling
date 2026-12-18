"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy and elasticity).
"""

from __future__ import annotations

import math
from datetime import date

from ..core.config import (
    BASE_ORDER_CONVERSION,
    DEFAULT_LOCATION_FACTOR,
    LOCATION_EXPOSURE_FACTORS,
    MAX_RATE,
)
from .time_series import build_period_volume_curves


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: dict[str, float], influence: float) -> float:
    """Category match multiplier: a more balanced mix matches more demand.

    The diversity score is the normalized Shannon entropy of the category
    proportions; the category influence factor scales the result (default 1.0).
    """
    positive = [float(value) for value in categories.values() if float(value) > 0]
    diversity = 0.0
    if len(positive) > 1:
        total = sum(positive)
        entropy = -sum((value / total) * math.log(value / total) for value in positive)
        diversity = entropy / math.log(len(positive))
    return (0.9 + 0.2 * diversity) * influence


def price_demand_multiplier(subsidy_rate: float, elasticity_coefficient: float) -> float:
    """Demand uplift caused by a platform subsidy lowering the customer price.

    Price change is -subsidy_rate; demand change = -elasticity * price change.
    """
    return 1.0 + elasticity_coefficient * subsidy_rate


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and related customer metrics for a project."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = category_match_factor(project.categories, project.category_influence)
    in_store_conversion = clamp(project.conversion_rate * category_match, 0.0, MAX_RATE)

    demand_multiplier = price_demand_multiplier(project.subsidy_rate, project.elasticity_coefficient)
    order_conversion = clamp(BASE_ORDER_CONVERSION * demand_multiplier, 0.0, MAX_RATE)

    daily_orders = exposure * in_store_conversion * order_conversion
    unit_price = customer_unit_price(project.avg_item_price, project.subsidy_rate)

    return {
        "forecast_date": date.today().isoformat(),
        "location_factor": location_factor,
        "exposure_value": exposure,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_conversion,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": project.subsidy_rate,
        "elasticity_coefficient": project.elasticity_coefficient,
        "category_influence": project.category_influence,
        "price_demand_multiplier": demand_multiplier,
        "customer_unit_price": unit_price,
        "predicted_daily_orders": daily_orders,
        "conversion_rates": [
            {"stage": "in_store", "value": in_store_conversion},
            {"stage": "order", "value": order_conversion},
        ],
        "time_series_curves": build_period_volume_curves(daily_orders),
    }
