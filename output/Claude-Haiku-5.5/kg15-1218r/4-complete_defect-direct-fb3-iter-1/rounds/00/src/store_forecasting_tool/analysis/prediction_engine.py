"""Three-tier order volume forecasting engine.

Chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy and elasticity)
    -> category influence factor
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import fluctuation_curves

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

_PARAMETERS: Dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}

LOCATION_EXPOSURE_FACTORS = {
    "transport hub": 0.85,
    "tourist": 0.80,
    "commercial": 0.75,
    "business": 0.70,
    "university": 0.65,
    "mixed": 0.60,
    "residential": 0.50,
}
DEFAULT_EXPOSURE_FACTOR = 0.60
BASE_IN_STORE_RATE = 0.50


def get_parameters() -> Dict[str, float]:
    """Return the currently active forecasting parameters."""
    return dict(_PARAMETERS)


def set_parameters(
    platform_subsidy_rate: float = None,
    price_elasticity: float = None,
    category_influence: float = None,
) -> Dict[str, float]:
    """Update forecasting parameters; None keeps the current value."""
    if platform_subsidy_rate is not None:
        value = float(platform_subsidy_rate)
        if not 0.0 <= value <= 0.5:
            raise ValueError("platform subsidy rate must be between 0 and 0.5")
        _PARAMETERS["platform_subsidy_rate"] = value
    if price_elasticity is not None:
        value = float(price_elasticity)
        if not 0.0 <= value <= 5.0:
            raise ValueError("price elasticity must be between 0 and 5")
        _PARAMETERS["price_elasticity"] = value
    if category_influence is not None:
        value = float(category_influence)
        if not 0.1 <= value <= 3.0:
            raise ValueError("category influence must be between 0.1 and 3.0")
        _PARAMETERS["category_influence"] = value
    return get_parameters()


def reset_parameters() -> Dict[str, float]:
    """Restore default forecasting parameters."""
    _PARAMETERS["platform_subsidy_rate"] = DEFAULT_PLATFORM_SUBSIDY_RATE
    _PARAMETERS["price_elasticity"] = DEFAULT_PRICE_ELASTICITY
    _PARAMETERS["category_influence"] = DEFAULT_CATEGORY_INFLUENCE
    return get_parameters()


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure factor derived from the business district type."""
    key = business_circle_type.strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in key:
            return factor
    return DEFAULT_EXPOSURE_FACTOR


def category_match_factor(categories: Dict[str, float]) -> float:
    """Category match multiplier in [0.8, 1.2] based on menu diversity (1 - HHI)."""
    positive = [v for v in categories.values() if v > 0]
    total = sum(positive)
    if total <= 0:
        return 0.8
    shares = [v / total for v in positive]
    hhi = sum(s * s for s in shares)
    diversity = 1.0 - hhi
    return 0.8 + 0.4 * diversity


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the fluctuation profile for a project."""
    params = get_parameters()

    exposure = location_exposure_factor(project.business_circle_type)
    exposed_customers = project.daily_customers * exposure

    category_match = category_match_factor(project.categories)
    in_store_rate = min(1.0, BASE_IN_STORE_RATE * category_match)
    in_store_customers = exposed_customers * in_store_rate

    subsidy = params["platform_subsidy_rate"]
    effective_unit_price = project.avg_item_price * (1.0 - subsidy)
    demand_uplift = 1.0 + params["price_elasticity"] * subsidy
    order_conversion = min(1.0, project.conversion_rate * demand_uplift)

    predicted_daily_orders = (
        in_store_customers * order_conversion * params["category_influence"]
    )
    curves = fluctuation_curves(predicted_daily_orders)

    return {
        "exposure_factor": exposure,
        "exposed_customers": exposed_customers,
        "category_match": category_match,
        "in_store_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_conversion,
        "category_influence": params["category_influence"],
        "platform_subsidy_rate": subsidy,
        "price_elasticity": params["price_elasticity"],
        "effective_unit_price": effective_unit_price,
        "predicted_daily_orders": predicted_daily_orders,
        "weekly_profile": curves["weekly_profile"],
        "daily_orders_by_weekday": curves["daily_orders_by_weekday"],
        "period_orders": curves["period_orders"],
    }
