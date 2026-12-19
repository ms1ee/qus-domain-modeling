"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity and platform subsidy).
"""
from __future__ import annotations

import math
from typing import Dict, Mapping, Optional

from ..core.project_models import Project
from .time_series import build_weekly_volume_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
REFERENCE_PRICE = 30.0
BASE_IN_STORE_CONVERSION = 0.40
DEFAULT_EXPOSURE_RATE = 0.65
EXPOSURE_BY_BUSINESS_CIRCLE: Dict[str, float] = {
    "transport hub": 0.90,
    "commercial": 0.85,
    "office": 0.80,
    "university": 0.75,
    "tourist": 0.70,
    "residential": 0.60,
    "community": 0.60,
}
FORECAST_METHOD = (
    "Conversion chain (exposure -> in-store conversion -> order conversion) "
    "with STL weekly volume decomposition"
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def category_diversity(categories: Mapping[str, float]) -> float:
    """Normalized Simpson diversity of the category mix (0 = single category, 1 = even mix)."""
    shares = [v for v in categories.values() if v > 0]
    k = len(shares)
    if k <= 1:
        return 0.0
    simpson = 1.0 - sum(p * p for p in shares)
    return _clamp(simpson / (1.0 - 1.0 / k), 0.0, 1.0)


def category_factor_match(categories: Mapping[str, float],
                          influence_factors: Mapping[str, float]) -> float:
    """Proportion-weighted average of per-category influence factors (default 1.0)."""
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    return sum(ratio * float(influence_factors.get(name, 1.0))
               for name, ratio in categories.items()) / total


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
    category_influence_factors: Optional[Mapping[str, float]] = None,
) -> Dict[str, object]:
    """Forecast daily orders with adjustable subsidy, elasticity and category influence."""
    subsidy = _clamp(float(subsidy_rate), 0.0, 0.5)
    elasticity = max(0.0, float(price_elasticity))
    cat_influence = max(0.0, float(category_influence))
    base_price = float(project.avg_item_price)

    exposure = EXPOSURE_BY_BUSINESS_CIRCLE.get(
        project.business_circle_type.strip().lower(), DEFAULT_EXPOSURE_RATE
    )
    diversity = category_diversity(project.categories)
    factor_match = category_factor_match(project.categories, category_influence_factors or {})
    in_store_conversion = _clamp(
        BASE_IN_STORE_CONVERSION * (0.8 + 0.4 * diversity) * cat_influence * factor_match,
        0.0,
        1.0,
    )

    effective_price = base_price * (1.0 - subsidy)
    demand_multiplier = 1.0 + elasticity * subsidy
    price_factor = (
        _clamp(math.sqrt(REFERENCE_PRICE / base_price), 0.6, 1.2) if base_price > 0 else 1.0
    )
    order_conversion = _clamp(project.conversion_rate * demand_multiplier * price_factor, 0.0, 1.0)

    exposed_customers = float(project.daily_customers) * exposure
    in_store_visitors = exposed_customers * in_store_conversion
    daily_orders = in_store_visitors * order_conversion

    curves = build_weekly_volume_curves(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": effective_price,
        "base_item_price": base_price,
        "subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence": cat_influence,
        "exposure_rate": exposure,
        "exposed_customers": exposed_customers,
        "in_store_conversion_rate": in_store_conversion,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_conversion,
        "category_diversity": diversity,
        "volume_curves": curves,
        "forecast_method": FORECAST_METHOD,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and customer unit price with default parameters."""
    return predict_with_parameters(project)
