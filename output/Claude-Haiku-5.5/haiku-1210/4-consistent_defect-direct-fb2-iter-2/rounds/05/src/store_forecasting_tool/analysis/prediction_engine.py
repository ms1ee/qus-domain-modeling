"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple

from ..core.defaults import (
    BASE_ORDER_CONVERSION,
    CATEGORY_MATCH_BASE,
    CATEGORY_MATCH_SPAN,
    DEFAULT_LOCATION_FACTOR,
    LOCATION_FACTORS,
)
from ..core.project_models import Project
from .time_series import build_fluctuation_curves


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    text = str(business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match(categories: Dict[str, float]) -> Tuple[float, float]:
    """Return (category match factor, normalized diversity in [0, 1]).

    Diversity is the normalized Shannon entropy of the category proportions.
    A more balanced category structure yields a higher match factor.
    """
    ratios = [float(value) for value in categories.values() if float(value) > 0]
    if len(ratios) <= 1:
        diversity = 0.0
    else:
        total = sum(ratios)
        entropy = -sum((r / total) * math.log(r / total) for r in ratios)
        diversity = _clamp(entropy / math.log(len(ratios)), 0.0, 1.0)
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity, diversity


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and related forecasting details."""
    # Stage 1: exposure prediction from location factors
    loc = location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * loc

    # Stage 2: in-store conversion based on category match
    match, diversity = category_match(project.categories)
    category_factor = match * project.category_influence_factor
    in_store = _clamp(project.conversion_rate * category_factor, 0.0, 1.0)

    # Stage 3: order conversion based on price sensitivity to platform subsidy
    subsidy_uplift = 1.0 + project.price_elasticity * project.subsidy_rate
    order_conversion = _clamp(BASE_ORDER_CONVERSION * subsidy_uplift, 0.0, 1.0)

    daily_orders = exposure * in_store * order_conversion
    effective_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    curves = build_fluctuation_curves()
    period_orders = {
        "weekday": daily_orders * float(curves["weekday"]),
        "weekend": daily_orders * float(curves["weekend"]),
        "holiday": daily_orders * float(curves["holiday"]),
    }

    return {
        "exposure_visits": exposure,
        "location_factor": loc,
        "category_diversity": diversity,
        "category_match_factor": match,
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion_rate": in_store,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "subsidy_uplift": subsidy_uplift,
        "order_conversion_rate": order_conversion,
        "predicted_daily_orders": daily_orders,
        "effective_unit_price": effective_price,
        "fluctuation_curve": curves,
        "period_orders": period_orders,
    }
