"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factors) -> in-store conversion
(category match) -> order conversion (price sensitivity via subsidy).
"""

from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_order_volume_curves

ORDER_BASE_CONVERSION = 0.85
DEFAULT_EXPOSURE_RATE = 0.25
EXPOSURE_BY_BUSINESS_CIRCLE = {
    "cbd": 0.35,
    "central business district": 0.35,
    "transit hub": 0.33,
    "mall": 0.32,
    "campus": 0.30,
    "office": 0.28,
    "tourist": 0.27,
    "street": 0.26,
    "residential": 0.22,
    "industrial park": 0.20,
}


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def category_match_score(categories: Dict[str, float]) -> float:
    """Normalized entropy (0..1) of the category mix; higher means a balanced menu."""
    ratios = [value for value in categories.values() if value > 0]
    if len(ratios) <= 1:
        return 0.0
    total = sum(ratios)
    entropy = 0.0
    for ratio in ratios:
        probability = ratio / total
        entropy -= probability * math.log(probability)
    return _clamp(entropy / math.log(len(ratios)))


def estimate_exposure_rate(project: Project) -> float:
    """Exposure prediction based on the business district type."""
    key = project.business_circle_type.strip().lower()
    return _clamp(EXPOSURE_BY_BUSINESS_CIRCLE.get(key, DEFAULT_EXPOSURE_RATE))


def estimate_in_store_conversion(project: Project) -> float:
    """In-store conversion based on category match and the category influence factor."""
    balance = category_match_score(project.categories)
    match_factor = 0.9 + 0.2 * balance
    return _clamp(project.conversion_rate * match_factor * project.category_influence_factor)


def estimate_order_conversion(project: Project) -> float:
    """Order conversion based on price sensitivity: subsidy lowers price, lifting demand."""
    lift = project.price_elasticity_coefficient * project.platform_subsidy_rate
    return _clamp(ORDER_BASE_CONVERSION * (1.0 + lift))


def customer_unit_price(project: Project) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and the weekday/weekend/holiday volume curves."""
    exposure_rate = estimate_exposure_rate(project)
    exposed_customers = project.daily_customers * exposure_rate
    in_store_rate = estimate_in_store_conversion(project)
    order_rate = estimate_order_conversion(project)
    daily_orders = exposed_customers * in_store_rate * order_rate

    return {
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity_coefficient": project.price_elasticity_coefficient,
        "category_influence_factor": project.category_influence_factor,
        "category_balance": category_match_score(project.categories),
        "customer_unit_price": customer_unit_price(project),
        "predicted_daily_orders": daily_orders,
        "order_volume_curves": build_order_volume_curves(daily_orders),
    }
