"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from ..core.project_models import Project
from .time_series import DAY_NAMES, weekly_seasonal_factors

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_HOLIDAY_UPLIFT = 1.30
BASE_ORDER_CONVERSION = 0.60

_DEFAULT_SIMULATION_PARAMS: Dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    "holiday_uplift": DEFAULT_HOLIDAY_UPLIFT,
}

SIMULATION_PARAMS: Dict[str, float] = dict(_DEFAULT_SIMULATION_PARAMS)

_PARAM_RANGES = {
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
    "holiday_uplift": (1.0, 3.0),
}

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.15,
    "office": 1.10,
    "mixed": 1.05,
    "university": 1.05,
    "tourist": 1.20,
    "transport hub": 1.25,
    "residential": 0.95,
    "suburban": 0.85,
}

_WEEKLY_FACTORS: Optional[List[float]] = None


def reset_simulation_params() -> None:
    """Restore default simulation parameters."""
    SIMULATION_PARAMS.clear()
    SIMULATION_PARAMS.update(_DEFAULT_SIMULATION_PARAMS)


def set_simulation_param(name: str, value: float) -> None:
    """Set a simulation parameter after range checking."""
    if name not in _PARAM_RANGES:
        raise KeyError(f"Unknown simulation parameter '{name}'.")
    low, high = _PARAM_RANGES[name]
    number = float(value)
    if math.isnan(number) or number < low or number > high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    SIMULATION_PARAMS[name] = number


def get_location_factor(project: Project) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(project.business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, 1.0)


def category_match_factor(categories: Dict[str, float], influence: float) -> float:
    """Category match based on the diversity (normalised entropy) of the menu mix."""
    ratios = [float(v) for v in (categories or {}).values() if float(v) > 0]
    if len(ratios) <= 1:
        diversity = 0.0
    else:
        total = sum(ratios)
        probs = [r / total for r in ratios]
        entropy = -sum(p * math.log(p) for p in probs)
        diversity = entropy / math.log(len(probs))
    return (0.85 + 0.30 * diversity) * influence


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def order_conversion_rate(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate; a subsidy-driven price drop lifts demand by elasticity * drop."""
    demand_uplift = 1.0 + elasticity * subsidy_rate
    return min(1.0, BASE_ORDER_CONVERSION * demand_uplift)


def _weekly_factors() -> List[float]:
    global _WEEKLY_FACTORS
    if _WEEKLY_FACTORS is None:
        _WEEKLY_FACTORS = weekly_seasonal_factors()
    return list(_WEEKLY_FACTORS)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and period-based fluctuation curves."""
    subsidy = SIMULATION_PARAMS["platform_subsidy_rate"]
    elasticity = SIMULATION_PARAMS["price_elasticity"]
    influence = SIMULATION_PARAMS["category_influence"]
    holiday_uplift = SIMULATION_PARAMS["holiday_uplift"]

    location_factor = get_location_factor(project)
    exposure = project.daily_customers * location_factor

    cat_match = category_match_factor(project.categories, influence)
    in_store_conversion = min(1.0, project.conversion_rate * cat_match)

    order_conversion = order_conversion_rate(subsidy, elasticity)
    predicted = exposure * in_store_conversion * order_conversion

    factors = _weekly_factors()
    weekly_curve = {DAY_NAMES[i]: round(predicted * factors[i], 2) for i in range(7)}
    weekday_avg = sum(factors[0:5]) / 5.0 * predicted
    weekend_avg = sum(factors[5:7]) / 2.0 * predicted
    holiday = weekend_avg * holiday_uplift

    return {
        "location_factor": location_factor,
        "exposure_customers": exposure,
        "category_match": cat_match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence": influence,
        "holiday_uplift": holiday_uplift,
        "predicted_daily_orders": predicted,
        "customer_unit_price": customer_unit_price(project.avg_item_price, subsidy),
        "weekly_curve": weekly_curve,
        "period_orders": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": holiday,
        },
        "stl_factors": factors,
    }
