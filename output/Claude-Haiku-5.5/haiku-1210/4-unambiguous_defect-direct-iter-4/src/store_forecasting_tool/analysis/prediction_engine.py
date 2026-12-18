"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any

from ..core.benchmarks import CATEGORY_APPEAL, LOCATION_FACTORS
from ..core.project_models import Project
from .time_series import build_order_fluctuation

BASE_ORDER_CONVERSION = 0.75
MAX_ORDER_CONVERSION = 0.95
MAX_SUBSIDY_RATE = 0.95


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def _category_appeal(name: str) -> float:
    lowered = str(name).lower()
    for keyword, value in CATEGORY_APPEAL.items():
        if keyword in lowered:
            return value
    return 1.0


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    positive = {k: max(float(v), 0.0) for k, v in categories.items()}
    total = sum(positive.values())
    if total <= 0:
        return {}
    return {k: v / total for k, v in positive.items()}


def get_category_match(categories: dict[str, float]) -> float:
    """Appeal-weighted category match factor (about 1.0 for a neutral mix)."""
    normalized = normalize_categories(categories)
    if not normalized:
        return 1.0
    return sum(share * _category_appeal(name) for name, share in normalized.items())


def calculate_price_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier caused by a platform subsidy lowering the customer unit price.

    Constant-elasticity model: demand ratio = (paid price / list price) ** (-elasticity).
    """
    subsidy = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    elastic = max(float(elasticity), 0.0)
    return (1.0 - subsidy) ** (-elastic)


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast average daily orders and the order fluctuation curve for a project."""
    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, MAX_SUBSIDY_RATE)

    location_factor = get_location_factor(project.business_circle_type)
    daily_exposure = max(float(project.daily_customers), 0.0) * location_factor

    category_match = get_category_match(project.categories)
    influence = max(float(project.category_influence_factor), 0.0)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match * influence, 0.0, 1.0)
    in_store_visitors = daily_exposure * in_store_rate

    price_multiplier = calculate_price_multiplier(subsidy, project.price_elasticity)
    order_conversion = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * price_multiplier)

    predicted_orders = in_store_visitors * order_conversion
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    fluctuation = build_order_fluctuation(predicted_orders)

    result: dict[str, Any] = {
        "daily_exposure": daily_exposure,
        "location_factor": location_factor,
        "category_match_factor": category_match,
        "category_influence_factor": influence,
        "in_store_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "price_multiplier": price_multiplier,
        "order_conversion_rate": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": float(project.price_elasticity),
        "list_item_price": float(project.avg_item_price),
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted_orders,
    }
    result.update(fluctuation)
    return result
