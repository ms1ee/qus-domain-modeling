"""Three-tier order volume forecasting engine.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity and platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.15,
    "business district": 1.15,
    "office": 1.10,
    "university": 1.05,
    "mixed": 1.08,
    "residential": 1.00,
    "community": 1.00,
    "tourist": 1.20,
    "transport hub": 1.25,
}
IDEAL_CATEGORY_MIX = (0.50, 0.30, 0.20)
BASE_ORDER_RATE = 0.75
MAX_ORDER_RATE = 0.95
REFERENCE_PRICE = 35.0
PRICE_PENALTY_SLOPE = 0.5


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier from the business district type."""
    return LOCATION_FACTORS.get(business_circle_type.strip().lower(), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Score in [0, 1]: 1 means the category mix equals the ideal mix (compared by sorted shares)."""
    actual = sorted((float(v) for v in categories.values()), reverse=True)
    ideal = list(IDEAL_CATEGORY_MIX)
    size = max(len(actual), len(ideal))
    actual += [0.0] * (size - len(actual))
    ideal += [0.0] * (size - len(ideal))
    distance = sum(abs(a - b) for a, b in zip(actual, ideal))
    return max(0.0, 1.0 - 0.5 * distance)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and the order fluctuation curves."""
    exposure_factor = location_factor(project.business_circle_type)
    exposed_customers = project.daily_customers * exposure_factor

    match_score = category_match_score(project.categories)
    category_factor = 0.7 + 0.3 * match_score
    in_store_rate = _clamp(
        project.conversion_rate * category_factor * project.category_influence, 0.0, 1.0
    )
    in_store_customers = exposed_customers * in_store_rate

    customer_price = project.avg_item_price * (1.0 - project.subsidy_rate)
    price_ratio = customer_price / REFERENCE_PRICE
    price_penalty = 1.0 / (1.0 + PRICE_PENALTY_SLOPE * max(0.0, price_ratio - 1.0))
    subsidy_uplift = 1.0 + project.price_elasticity * project.subsidy_rate
    order_rate = _clamp(BASE_ORDER_RATE * subsidy_uplift * price_penalty, 0.0, MAX_ORDER_RATE)

    predicted_daily_orders = in_store_customers * order_rate
    curves = build_fluctuation_curves(predicted_daily_orders)

    result: Dict[str, Any] = {
        "exposed_customers": exposed_customers,
        "location_factor": exposure_factor,
        "category_match_score": match_score,
        "category_factor": category_factor,
        "category_influence": project.category_influence,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "customer_unit_price": customer_price,
        "price_penalty": price_penalty,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted_daily_orders,
    }
    result.update(curves)
    return result
