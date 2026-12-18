"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity and platform subsidy elasticity)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from ..core.project_models import Project
from .seasonality import build_weekly_fluctuation


@dataclass
class ForecastParameters:
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0
    holiday_uplift: float = 1.10
    base_order_conversion: float = 0.60
    reference_price: float = 35.0


DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "business": 1.15,
    "office": 1.15,
    "tourist": 1.25,
    "university": 1.10,
    "mixed": 1.10,
    "residential": 1.00,
    "community": 1.00,
}

_ACTIVE = ForecastParameters()


def get_parameters() -> ForecastParameters:
    """Return the active forecast parameters."""
    return _ACTIVE


def set_parameters(**overrides: float) -> ForecastParameters:
    """Update active forecast parameters with range validation."""
    for key, value in overrides.items():
        if not hasattr(_ACTIVE, key):
            raise KeyError(f"unknown forecast parameter: {key}")
        setattr(_ACTIVE, key, float(value))
    if not 0.0 <= _ACTIVE.platform_subsidy_rate <= 0.5:
        raise ValueError("platform subsidy rate must be within [0, 0.5]")
    if not 0.0 <= _ACTIVE.price_elasticity <= 5.0:
        raise ValueError("price elasticity must be within [0, 5]")
    if not 0.1 <= _ACTIVE.category_influence <= 3.0:
        raise ValueError("category influence must be within [0.1, 3]")
    if _ACTIVE.reference_price <= 0:
        raise ValueError("reference price must be positive")
    return _ACTIVE


def reset_parameters() -> ForecastParameters:
    """Restore default forecast parameters."""
    defaults = ForecastParameters()
    for key, value in defaults.__dict__.items():
        setattr(_ACTIVE, key, value)
    return _ACTIVE


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    key = (business_circle_type or "").strip().lower()
    if key in LOCATION_FACTORS:
        return LOCATION_FACTORS[key]
    for name, factor in LOCATION_FACTORS.items():
        if name in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0.8, 1.2] based on normalized category diversity."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return 1.0
    if len(values) == 1:
        return 0.8
    total = sum(values)
    shares = [v / total for v in values]
    diversity = 1.0 - sum(s * s for s in shares)
    max_diversity = 1.0 - 1.0 / len(values)
    normalized = diversity / max_diversity if max_diversity > 0 else 0.0
    return 0.8 + 0.4 * normalized


def _order_conversion_rate(list_price: float, params: ForecastParameters) -> float:
    ratio = max(list_price, 1e-9) / params.reference_price
    price_factor = min(max(ratio ** -0.5, 0.6), 1.4)
    subsidy_uplift = 1.0 + params.price_elasticity * params.platform_subsidy_rate
    return min(max(params.base_order_conversion * price_factor * subsidy_uplift, 0.0), 1.0)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and weekly fluctuation for a project."""
    params = get_parameters()

    loc = location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * loc

    cat_score = category_match_score(project.categories)
    in_store = min(max(project.conversion_rate * cat_score * params.category_influence, 0.0), 1.0)

    order_rate = _order_conversion_rate(project.avg_item_price, params)
    orders = exposure * in_store * order_rate

    effective_price = project.avg_item_price * (1.0 - params.platform_subsidy_rate)

    fluct = build_weekly_fluctuation(holiday_uplift=params.holiday_uplift)
    labels = fluct["day_labels"]
    mults = fluct["daily_multipliers"]
    curve = {label: round(orders * m, 2) for label, m in zip(labels, mults)}

    return {
        "exposure_customers": exposure,
        "location_factor": loc,
        "category_match_score": cat_score,
        "in_store_conversion_rate": in_store,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": orders,
        "list_price": project.avg_item_price,
        "effective_item_price": effective_price,
        "subsidy_rate": params.platform_subsidy_rate,
        "price_elasticity": params.price_elasticity,
        "category_influence": params.category_influence,
        "weekday_orders": orders * fluct["weekday"],
        "weekend_orders": orders * fluct["weekend"],
        "holiday_orders": orders * fluct["holiday"],
        "fluctuation_curve": curve,
        "fluctuation_multipliers": list(mults),
    }
