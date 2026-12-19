"""Three-tier order volume forecasting engine.

exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy elasticity)
"""

from __future__ import annotations

import math
from typing import Dict

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)
from .time_series import build_volume_curves

BASE_EXPOSURE_RATE = 0.6
LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.0,
    "office": 0.9,
    "residential": 0.8,
    "tourist": 1.15,
    "university": 0.95,
    "transit": 1.1,
    "mixed": 0.95,
}
DEFAULT_LOCATION_FACTOR = 0.85

CATEGORY_MATCH_BASE = 0.9
CATEGORY_MATCH_SPAN = 0.2

BASE_ORDER_CONVERSION_RATE = 0.85
BENCHMARK_UNIT_PRICE = 35.0
PRICE_SENSITIVITY_EXPONENT = 0.5


def estimate_exposure_rate(project) -> float:
    """Exposure rate derived from the business district type."""
    key = str(getattr(project, "business_circle_type", "")).strip().lower()
    factor = LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)
    return min(1.0, BASE_EXPOSURE_RATE * factor)


def category_match_factor(categories: Dict[str, float]) -> float:
    """Category match score in [0.9, 1.1] based on the diversity of the category mix."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(ratios)
    if len(ratios) < 2 or total <= 0:
        return CATEGORY_MATCH_BASE
    probabilities = [r / total for r in ratios]
    entropy = -sum(p * math.log(p) for p in probabilities)
    diversity = entropy / math.log(len(probabilities))
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity


def estimate_order_conversion(subsidized_price: float, subsidy_rate: float, elasticity: float):
    """Return (order conversion rate, demand uplift) for the given subsidized price."""
    demand_uplift = 1.0 + elasticity * subsidy_rate
    if subsidized_price <= 0:
        price_factor = 0.0
    else:
        price_factor = min(1.0, (BENCHMARK_UNIT_PRICE / subsidized_price) ** PRICE_SENSITIVITY_EXPONENT)
    rate = min(1.0, BASE_ORDER_CONVERSION_RATE * price_factor * demand_uplift)
    return rate, demand_uplift


def predict_daily_orders(project) -> dict:
    """Forecast daily order volume and fluctuation curves for a project."""
    subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_influence = max(
        0.0, float(getattr(project, "category_influence", DEFAULT_CATEGORY_INFLUENCE))
    )

    exposure_rate = estimate_exposure_rate(project)
    exposure_count = float(project.daily_customers) * exposure_rate

    match_factor = category_match_factor(project.categories)
    in_store_rate = min(1.0, float(project.conversion_rate) * match_factor)
    in_store_visitors = exposure_count * in_store_rate

    subsidized_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    order_rate, demand_uplift = estimate_order_conversion(subsidized_price, subsidy_rate, elasticity)

    predicted_orders = max(0.0, in_store_visitors * order_rate * category_influence)
    curves = build_volume_curves(predicted_orders)

    return {
        "exposure_rate": exposure_rate,
        "exposure_count": exposure_count,
        "category_match_factor": match_factor,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidized_unit_price": subsidized_price,
        "demand_uplift": demand_uplift,
        "order_conversion_rate": order_rate,
        "category_influence": category_influence,
        "predicted_daily_orders": predicted_orders,
        "volume_curves": curves,
    }
