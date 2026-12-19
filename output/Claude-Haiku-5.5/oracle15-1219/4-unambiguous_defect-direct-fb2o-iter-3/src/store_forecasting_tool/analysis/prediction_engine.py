"""Three-tier order volume forecasting engine.

exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity and platform subsidy).
"""
from __future__ import annotations

from ..core.project_models import Project
from .time_series import build_fluctuation_profile

BASE_ORDER_CONVERSION = 0.85
BENCHMARK_PRICE = 30.0
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS: dict[str, float] = {
    "core commercial": 1.20,
    "commercial": 1.15,
    "transport hub": 1.25,
    "tourist": 1.10,
    "office": 1.10,
    "campus": 1.00,
    "residential": 0.90,
    "community": 0.90,
    "industrial": 0.75,
}


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: dict[str, float]) -> float:
    """Category diversity based match factor in roughly [0.8, 1.2]."""
    positive = [float(v) for v in categories.values() if float(v) > 0]
    if not positive:
        return 0.8
    total = sum(positive)
    hhi = sum((v / total) ** 2 for v in positive)
    return 0.8 + 0.4 * (1.0 - hhi)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the period fluctuation curve."""
    if project.avg_item_price <= 0:
        raise ValueError("avg_item_price must be positive to forecast orders")

    subsidy = _clip(project.platform_subsidy_rate, 0.0, 0.9)
    elasticity = max(0.0, project.price_elasticity)

    # Stage 1: exposure based on location factors
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    # Stage 2: in-store conversion based on category match and category influence
    cat_match = category_match_factor(project.categories)
    in_store_rate = _clip(project.conversion_rate * cat_match * project.category_influence, 0.0, 1.0)

    # Stage 3: order conversion based on price sensitivity and subsidy
    effective_price = project.avg_item_price * (1.0 - subsidy)
    subsidy_uplift = 1.0 + elasticity * subsidy
    price_factor = _clip((BENCHMARK_PRICE / effective_price) ** 0.5, 0.5, 1.5)
    order_conversion = _clip(BASE_ORDER_CONVERSION * subsidy_uplift * price_factor, 0.0, 1.0)

    predicted_orders = exposure * in_store_rate * order_conversion
    fluctuation = build_fluctuation_profile(predicted_orders)

    return {
        "daily_customers": float(project.daily_customers),
        "location_factor": float(location_factor),
        "exposure": float(exposure),
        "category_match_factor": float(cat_match),
        "category_influence": float(project.category_influence),
        "in_store_conversion_rate": float(in_store_rate),
        "platform_subsidy_rate": float(subsidy),
        "price_elasticity": float(elasticity),
        "subsidy_uplift": float(subsidy_uplift),
        "price_factor": float(price_factor),
        "order_conversion_rate": float(order_conversion),
        "effective_price": float(effective_price),
        "predicted_daily_orders": float(predicted_orders),
        "fluctuation": fluctuation,
    }
