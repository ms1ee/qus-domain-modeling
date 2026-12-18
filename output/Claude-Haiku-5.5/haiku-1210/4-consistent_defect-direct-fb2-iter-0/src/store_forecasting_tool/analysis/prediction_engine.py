"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math
from typing import Dict

from ..core.project_models import Project
from .time_series import get_fluctuation_curves

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "core commercial": 1.30,
    "office": 1.20,
    "university": 1.15,
    "tourist": 1.10,
    "residential": 1.00,
    "suburban": 0.85,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_IN_STORE_CONVERSION = 0.35
CATEGORY_MATCH_BASE = 0.85
CATEGORY_MATCH_SPAN = 0.30
BENCHMARK_PRICE = 35.0


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business circle type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: Dict[str, float], influence: float) -> float:
    """In-store conversion multiplier from category match (menu diversity) and influence factor."""
    values = [v for v in categories.values() if v > 0]
    if len(values) <= 1:
        diversity = 0.0
    else:
        total = sum(values)
        entropy = -sum((v / total) * math.log(v / total) for v in values)
        diversity = entropy / math.log(len(values))
    return (CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity) * influence


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders with a two-tier conversion chain.

    Chain: exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity and platform subsidy demand lift).
    """
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_factor = category_match_factor(
        project.categories, project.category_influence_factor
    )
    in_store_rate = min(1.0, max(0.0, BASE_IN_STORE_CONVERSION * category_factor))
    visitors = exposure * in_store_rate

    subsidy = max(0.0, project.platform_subsidy_rate)
    demand_lift = 1.0 + project.price_elasticity * subsidy
    customer_price = max(project.avg_item_price * (1.0 - subsidy), 0.01)
    price_sensitivity = min(1.5, max(0.5, (BENCHMARK_PRICE / customer_price) ** 0.5))
    order_conversion = min(1.0, max(0.0, project.conversion_rate * demand_lift * price_sensitivity))

    orders = max(0.0, visitors * order_conversion)
    curves = get_fluctuation_curves()

    return {
        "location_factor": location_factor,
        "exposure_visitors": exposure,
        "category_factor": category_factor,
        "in_store_conversion": in_store_rate,
        "visitors_entering_store": visitors,
        "subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "demand_lift": demand_lift,
        "customer_unit_price": customer_price,
        "price_sensitivity_factor": price_sensitivity,
        "order_conversion_rate": order_conversion,
        "predicted_daily_orders": orders,
        "fluctuation_curves": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "weekday_orders": orders * curves["weekday"],
        "weekend_orders": orders * curves["weekend"],
        "holiday_orders": orders * curves["holiday"],
    }
