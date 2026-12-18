"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_order_series, stl_decompose, summarize_day_types

BASE_ORDER_CONVERSION = 0.8
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS: Dict[str, float] = {
    "cbd": 1.3,
    "transport hub": 1.25,
    "commercial": 1.2,
    "office": 1.15,
    "university": 1.1,
    "residential": 1.0,
    "community": 0.95,
    "scenic": 0.9,
}


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def calculate_category_match(categories: Dict[str, float], influence: float) -> float:
    """Category match factor: rewards balanced category structures, scaled by the influence factor."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    if len(ratios) <= 1:
        diversity = 0.0
    else:
        total = sum(ratios)
        probabilities = [r / total for r in ratios]
        entropy = -sum(p * math.log(p) for p in probabilities)
        diversity = entropy / math.log(len(probabilities))
    return influence * (0.9 + 0.2 * diversity)


def _clip(value: float) -> float:
    return min(max(value, 0.0), 1.0)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and the weekday/weekend/holiday fluctuation curves."""
    subsidy = project.platform_subsidy_rate
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = calculate_category_match(project.categories, project.category_influence)
    instore_rate = _clip(project.conversion_rate * category_match)

    # Price elasticity: a price cut of `subsidy` raises quantity by elasticity * subsidy.
    price_multiplier = 1.0 + project.price_elasticity * subsidy
    order_rate = _clip(BASE_ORDER_CONVERSION * price_multiplier)

    predicted_orders = exposure * instore_rate * order_rate
    effective_price = project.avg_item_price * (1.0 - subsidy)

    series = build_order_series(predicted_orders)
    decomposition = stl_decompose(series)
    curves = summarize_day_types(series, decomposition)

    return {
        "exposure": round(exposure, 2),
        "location_factor": location_factor,
        "category_match": round(category_match, 4),
        "instore_conversion_rate": round(instore_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "price_multiplier": round(price_multiplier, 4),
        "effective_customer_price": round(effective_price, 2),
        "predicted_daily_orders": round(predicted_orders, 2),
        "fluctuation_curves": curves,
    }
