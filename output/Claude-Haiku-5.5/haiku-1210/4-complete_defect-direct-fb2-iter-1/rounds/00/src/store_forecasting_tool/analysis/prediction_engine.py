"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor)  ->  in-store conversion (category match)
    ->  order conversion (price sensitivity with platform subsidy)
"""

from __future__ import annotations

from ..core.project_models import Project
from .assumptions import category_weight, get_assumptions, location_factor
from .time_series import compute_period_fluctuation


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def category_match_score(categories: dict) -> float:
    """Weighted category match score (1.0 when no categories are given)."""
    positive = {k: float(v) for k, v in categories.items() if float(v) > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    return sum(v * category_weight(k) for k, v in positive.items()) / total


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and period fluctuation curves for a project.

    Returns a dict containing (among others):
        predicted_daily_orders, effective_unit_price, in_store_conversion_rate,
        order_conversion_rate, subsidy_multiplier, period_order_curves,
        seasonal_strength.
    """
    assumptions = get_assumptions()

    loc = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * loc

    cat_match = category_match_score(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * cat_match, 0.0, 1.0)

    subsidy = _clamp(float(assumptions.subsidy_rate), 0.0, 0.9)
    subsidy_multiplier = (1.0 - subsidy) ** (-float(assumptions.price_elasticity))
    order_rate = _clamp(float(assumptions.order_conversion_base) * subsidy_multiplier, 0.0, 1.0)
    effective_price = float(project.avg_item_price) * (1.0 - subsidy)

    predicted = exposure * in_store_rate * order_rate * float(assumptions.category_influence)

    curves = compute_period_fluctuation(
        predicted, assumptions.weekend_lift, assumptions.holiday_lift
    )

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match": cat_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": float(assumptions.price_elasticity),
        "subsidy_multiplier": subsidy_multiplier,
        "effective_unit_price": effective_price,
        "category_influence": float(assumptions.category_influence),
        "predicted_daily_orders": predicted,
        "period_order_curves": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "period_multipliers": curves["multipliers"],
        "seasonal_strength": curves["seasonal_strength"],
    }
