"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factors) -> in-store conversion
(category match) -> order conversion (price sensitivity and platform subsidy).
"""

from __future__ import annotations

from ..core.config import (
    BASE_ORDER_CONVERSION,
    CATEGORY_MATCH_FLOOR,
    DEFAULT_DISTRICT_EXPOSURE,
    DISTRICT_EXPOSURE,
    MAX_ORDER_CONVERSION,
    TIER1_CITIES,
    TIER1_CITY_EXPOSURE_FACTOR,
)
from ..core.project_models import Project
from .time_series import build_demand_curves


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def estimate_exposure(project: Project) -> tuple[float, float]:
    """Return (exposure rate, location factor) from district type and city tier."""
    circle = project.business_circle_type.strip().lower()
    base = DISTRICT_EXPOSURE.get(circle, DEFAULT_DISTRICT_EXPOSURE)
    location_factor = (
        TIER1_CITY_EXPOSURE_FACTOR if project.city.strip().lower() in TIER1_CITIES else 1.0
    )
    return _clamp(base * location_factor, 0.0, 1.0), location_factor


def compute_category_match(categories: dict) -> float:
    """Category match score: closeness of the category mix to a balanced benchmark mix."""
    if not categories:
        return CATEGORY_MATCH_FLOOR
    ideal = 1.0 / len(categories)
    deviation = sum(abs(ratio - ideal) for ratio in categories.values())
    return _clamp(1.0 - 0.5 * deviation, CATEGORY_MATCH_FLOOR, 1.0)


def compute_order_conversion(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion lifted by the price reduction from the platform subsidy."""
    return _clamp(
        BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy_rate),
        0.0,
        MAX_ORDER_CONVERSION,
    )


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related demand indicators."""
    exposure, location_factor = estimate_exposure(project)
    category_match = compute_category_match(project.categories)
    in_store_conversion = _clamp(project.conversion_rate * category_match, 0.0, 1.0)
    order_conversion = compute_order_conversion(project.subsidy_rate, project.price_elasticity)
    customer_unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    daily_orders = (
        project.daily_customers
        * exposure
        * in_store_conversion
        * order_conversion
        * project.category_factor
    )
    curves = build_demand_curves(daily_orders)

    return {
        "exposure_rate": round(exposure, 4),
        "location_factor": round(location_factor, 4),
        "in_store_conversion_rate": round(in_store_conversion, 4),
        "category_match": round(category_match, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "subsidy_rate": round(project.subsidy_rate, 4),
        "price_elasticity": round(project.price_elasticity, 4),
        "category_factor": round(project.category_factor, 4),
        "list_item_price": round(project.avg_item_price, 2),
        "customer_unit_price": round(customer_unit_price, 2),
        "predicted_daily_orders": round(daily_orders, 2),
        "demand_curves": curves,
    }
