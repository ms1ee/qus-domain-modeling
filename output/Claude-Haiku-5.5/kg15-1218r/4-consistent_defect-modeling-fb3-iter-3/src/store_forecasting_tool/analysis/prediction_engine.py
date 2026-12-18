"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_volume_curves

BUSINESS_CIRCLE_EXPOSURE: Dict[str, float] = {
    "commercial": 1.00,
    "shopping_mall": 0.98,
    "transport_hub": 1.05,
    "tourist": 0.95,
    "office": 0.92,
    "university": 0.88,
    "residential": 0.78,
    "community": 0.75,
}
DEFAULT_EXPOSURE_FACTOR = 0.80
CATEGORY_BASE_MATCH = 0.85
CATEGORY_MATCH_RANGE = 0.15
IDEAL_CATEGORY_DIVERSITY = 0.60
BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95
REFERENCE_PRICE = 35.0
PRICE_FACTOR_BOUNDS = (0.5, 1.5)
MAX_SUBSIDY_RATE = 0.99


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def calculate_exposure_rate(project: Project) -> float:
    key = str(project.business_circle_type).strip().lower().replace(" ", "_")
    factor = BUSINESS_CIRCLE_EXPOSURE.get(key, DEFAULT_EXPOSURE_FACTOR)
    return _clamp(factor, 0.0, 1.0)


def calculate_category_match(project: Project) -> float:
    ratios = [max(float(v), 0.0) for v in project.categories.values()]
    total = sum(ratios)
    if total <= 0:
        diversity = 0.0
    else:
        shares = [r / total for r in ratios]
        diversity = 1.0 - sum(s * s for s in shares)
    match = CATEGORY_BASE_MATCH + CATEGORY_MATCH_RANGE * min(diversity / IDEAL_CATEGORY_DIVERSITY, 1.0)
    return match * float(project.category_influence_factor)


def calculate_subsidy_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier when the customer price is reduced by the subsidy rate."""
    s = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    return (1.0 / (1.0 - s)) ** float(elasticity)


def calculate_order_conversion(project: Project, subsidy_multiplier: float) -> float:
    price = float(project.avg_item_price)
    if price > 0:
        price_factor = _clamp((REFERENCE_PRICE / price) ** 0.5, *PRICE_FACTOR_BOUNDS)
    else:
        price_factor = 1.0
    return _clamp(BASE_ORDER_CONVERSION * price_factor * subsidy_multiplier, 0.0, MAX_ORDER_CONVERSION)


def predict_daily_orders(project: Project) -> Dict[str, object]:
    exposure_rate = calculate_exposure_rate(project)
    exposed_customers = max(float(project.daily_customers), 0.0) * exposure_rate
    category_match = calculate_category_match(project)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)
    subsidy_rate = _clamp(float(project.subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    subsidy_multiplier = calculate_subsidy_multiplier(subsidy_rate, project.price_elasticity)
    order_rate = calculate_order_conversion(project, subsidy_multiplier)

    predicted_orders = max(exposed_customers * in_store_rate * order_rate, 0.0)
    list_price = float(project.avg_item_price)
    effective_price = list_price * (1.0 - subsidy_rate)

    return {
        "exposure_rate": round(exposure_rate, 4),
        "exposed_customers": round(exposed_customers, 2),
        "category_match": round(category_match, 4),
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "subsidy_demand_multiplier": round(subsidy_multiplier, 4),
        "predicted_daily_orders": round(predicted_orders, 2),
        "list_price": round(list_price, 2),
        "effective_unit_price": round(effective_price, 2),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": float(project.price_elasticity),
        "category_influence_factor": float(project.category_influence_factor),
        "volume_curves": build_volume_curves(predicted_orders),
    }
