"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math
from typing import Dict, Mapping

from .time_series import build_demand_curves

LOCATION_FACTORS: Mapping[str, float] = {
    "commercial district": 1.20,
    "office": 1.10,
    "university": 1.00,
    "residential": 0.90,
    "transport hub": 1.30,
    "tourist": 1.15,
    "mixed": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.60
MAX_CATEGORY_MATCH = 1.2


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_diversity(categories: Mapping[str, float]) -> float:
    """Normalised Shannon entropy of the category mix, in [0, 1]."""
    values = [v for v in categories.values() if v > 0]
    if len(values) <= 1:
        return 0.0
    total = sum(values)
    probabilities = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    return entropy / math.log(len(values))


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and related customer metrics for a project."""
    # Stage 1: exposure from location factors
    location = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location

    # Stage 2: in-store conversion from category match
    influence = max(0.0, float(project.category_influence_factor))
    diversity = category_diversity(project.categories)
    category_match = _clamp(influence * (0.9 + 0.2 * diversity), 0.0, MAX_CATEGORY_MATCH)
    in_store_conversion = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    # Stage 3: order conversion from price sensitivity to platform subsidy
    subsidy = _clamp(float(project.subsidy_rate), 0.0, 1.0)
    elasticity = max(0.0, float(project.price_elasticity_coefficient))
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    price_multiplier = 1.0 + elasticity * subsidy
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_multiplier, 0.0, 1.0)

    average_daily_orders = exposure * in_store_conversion * order_conversion
    demand_curves = build_demand_curves(average_daily_orders)

    result: Dict[str, object] = {
        "exposure": exposure,
        "location_factor": location,
        "category_diversity": diversity,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_conversion,
        "order_conversion_rate": order_conversion,
        "average_daily_orders": average_daily_orders,
        "customer_unit_price": customer_unit_price,
        "subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": influence,
        "demand_curves": demand_curves,
    }
    return result
