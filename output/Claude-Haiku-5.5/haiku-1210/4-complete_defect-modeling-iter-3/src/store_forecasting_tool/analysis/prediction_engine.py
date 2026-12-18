"""Three-stage order volume forecasting.

exposure (location factor x customer flow)
  -> in-store conversion (category match x category influence factor)
  -> order conversion (base conversion x price response to platform subsidy)
"""

from __future__ import annotations

import math
from typing import Any, Dict, Mapping

from ..core.config import (
    BASE_IN_STORE_CONVERSION,
    CATEGORY_DEMAND_WEIGHTS,
    DEFAULT_LOCATION_FACTOR,
    HOLIDAY_UPLIFT,
    LOCATION_FACTORS,
)
from ..core.project_models import Project
from .time_series import build_weekly_profile


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def exposure_volume(project: Project) -> float:
    """Stage 1: potential exposure based on location factors."""
    return project.daily_customers * location_factor(project.business_circle_type)


def category_match_score(categories: Mapping[str, float]) -> float:
    """Proportion-weighted category demand score (1.0 when neutral)."""
    total = sum(max(ratio, 0.0) for ratio in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(ratio, 0.0) * CATEGORY_DEMAND_WEIGHTS.get(name, 1.0)
        for name, ratio in categories.items()
    )
    return weighted / total


def in_store_conversion(project: Project) -> float:
    """Stage 2: in-store conversion rate based on category match."""
    return _clamp(
        BASE_IN_STORE_CONVERSION
        * category_match_score(project.categories)
        * project.category_influence_factor
    )


def price_response_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier when the customer unit price is reduced by the subsidy.

    Price falls to (1 - s) * P, so demand scales by (1 - s) ** (-elasticity).
    """
    rate = _clamp(subsidy_rate, 0.0, 0.95)
    return (1.0 - rate) ** (-elasticity)


def order_conversion(project: Project) -> float:
    """Stage 3: order conversion rate adjusted for price sensitivity."""
    return _clamp(
        project.conversion_rate
        * price_response_multiplier(project.subsidy_rate, project.price_elasticity)
    )


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy discount."""
    rate = _clamp(project.subsidy_rate, 0.0, 0.95)
    return project.avg_item_price * (1.0 - rate)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and day-type volume curves."""
    exposure = exposure_volume(project)
    in_store = in_store_conversion(project)
    order_conv = order_conversion(project)
    predicted = max(exposure * in_store * order_conv, 0.0)

    profile, method = build_weekly_profile(predicted)
    weekday_avg = sum(profile[:5]) / 5.0
    weekend_avg = sum(profile[5:]) / 2.0

    return {
        "exposure": exposure,
        "location_factor": location_factor(project.business_circle_type),
        "category_match_score": category_match_score(project.categories),
        "in_store_conversion": in_store,
        "price_response_multiplier": price_response_multiplier(
            project.subsidy_rate, project.price_elasticity
        ),
        "order_conversion": order_conv,
        "predicted_daily_orders": predicted,
        "customer_unit_price": effective_unit_price(project),
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "weekly_profile": [predicted * value for value in profile],
        "volume_curves": {
            "weekday": predicted * weekday_avg,
            "weekend": predicted * weekend_avg,
            "holiday": predicted * weekend_avg * HOLIDAY_UPLIFT,
        },
        "decomposition_method": method,
    }
