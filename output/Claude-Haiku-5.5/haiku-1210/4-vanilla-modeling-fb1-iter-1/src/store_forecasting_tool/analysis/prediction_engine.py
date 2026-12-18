"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from ..config import (
    BASE_ORDER_CONVERSION,
    BENCHMARK_AVG_PRICE,
    CATEGORY_APPEAL,
    DEFAULT_EXPOSURE_RATE,
    LOCATION_EXPOSURE,
    PRICE_SENSITIVITY_SCALE,
)
from .time_series import build_volume_curves


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def estimate_exposure_rate(project) -> float:
    """Exposure rate predicted from the location (business district type)."""
    key = str(project.business_circle_type).strip().lower()
    return clamp(LOCATION_EXPOSURE.get(key, DEFAULT_EXPOSURE_RATE))


def compute_category_match(project) -> float:
    """Proportion-weighted category appeal score (1.0 = neutral)."""
    total = sum(max(v, 0.0) for v in project.categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(ratio, 0.0) * CATEGORY_APPEAL.get(str(name).strip().lower(), 1.0)
        for name, ratio in project.categories.items()
    )
    return weighted / total


def compute_subsidy_uplift(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand multiplier: (P1/P0) ** (-e), with P1/P0 = 1 - subsidy."""
    rate = clamp(subsidy_rate, 0.0, 0.95)
    return (1.0 - rate) ** (-max(elasticity, 0.0))


def compute_price_factor(avg_item_price: float, elasticity: float) -> float:
    """Price-level sensitivity relative to the industry benchmark price."""
    price = max(float(avg_item_price), 0.01)
    return (price / BENCHMARK_AVG_PRICE) ** (-max(elasticity, 0.0) * PRICE_SENSITIVITY_SCALE)


def predict_daily_orders(project) -> dict:
    """Predict average daily orders through the three-tier conversion chain."""
    exposure = estimate_exposure_rate(project)
    category_match = compute_category_match(project)
    in_store = clamp(project.conversion_rate * category_match * project.category_influence_factor)
    uplift = compute_subsidy_uplift(project.subsidy_rate, project.price_elasticity)
    price_factor = compute_price_factor(project.avg_item_price, project.price_elasticity)
    order_conversion = clamp(BASE_ORDER_CONVERSION * uplift * price_factor)

    predicted = max(float(project.daily_customers), 0.0) * exposure * in_store * order_conversion
    subsidy_rate = clamp(project.subsidy_rate, 0.0, 0.95)
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    return {
        "exposure_rate": exposure,
        "category_match": category_match,
        "in_store_conversion_rate": in_store,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": float(project.price_elasticity),
        "subsidy_uplift": uplift,
        "price_factor": price_factor,
        "order_conversion_rate": order_conversion,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted,
        "volume_curves": build_volume_curves(predicted),
    }
