"""Order volume forecasting engine.

Conversion chain:
    exposure (daily passing customers x location factor)
    -> in-store conversion (conversion rate x category match)
    -> order conversion (base order rate x price sensitivity x subsidy uplift)
"""

from __future__ import annotations

from ..core.project_models import Project
from .time_series import build_order_fluctuation_curves


DEFAULT_SUBSIDY_RATE: float = 0.05
DEFAULT_PRICE_ELASTICITY: float = 1.5
DEFAULT_CATEGORY_INFLUENCE: float = 1.0
REFERENCE_PRICE: float = 30.0
BASE_ORDER_CONVERSION: float = 0.6
DAYS_PER_MONTH: int = 30

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "transit": 1.15,
    "tourist": 1.15,
    "business": 1.10,
    "office": 1.10,
    "mixed": 1.05,
    "university": 1.05,
    "community": 0.95,
    "residential": 0.95,
}

CATEGORY_DEMAND_INDEX: dict[str, float] = {
    "staple": 1.00,
    "main": 1.05,
    "drink": 1.10,
    "beverage": 1.10,
    "dessert": 1.05,
    "snack": 0.95,
    "side": 0.95,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    text = str(business_circle_type).strip().lower()
    for key, factor in LOCATION_EXPOSURE_FACTORS.items():
        if key in text:
            return factor
    return 1.0


def _category_index(name: str) -> float:
    text = str(name).strip().lower()
    for key, index in CATEGORY_DEMAND_INDEX.items():
        if key in text:
            return index
    return 1.0


def category_match_score(categories: dict[str, float]) -> float:
    """Demand-weighted average category match (1.0 means neutral)."""
    total = sum(float(v) for v in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(float(v) * _category_index(k) for k, v in categories.items())
    return weighted / total


def _check_parameters(subsidy_rate: float, price_elasticity: float, category_influence: float) -> None:
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy rate must be in [0, 1)")
    if price_elasticity < 0.0:
        raise ValueError("price elasticity must be non-negative")
    if category_influence <= 0.0:
        raise ValueError("category influence factor must be positive")


def simulate_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Run the two-tier conversion model with adjustable parameters."""
    _check_parameters(subsidy_rate, price_elasticity, category_influence)
    if project.avg_item_price <= 0:
        raise ValueError("average item price must be positive")

    location_factor = get_location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    match_score = category_match_score(project.categories)
    category_factor = match_score * category_influence
    in_store_conversion = _clamp(float(project.conversion_rate) * category_factor, 0.0, 1.0)

    price_factor = _clamp((REFERENCE_PRICE / float(project.avg_item_price)) ** 0.5, 0.6, 1.4)
    subsidy_uplift = 1.0 + price_elasticity * subsidy_rate
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_factor * subsidy_uplift, 0.0, 1.0)

    predicted_daily = exposure * in_store_conversion * order_conversion
    effective_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    curves = build_order_fluctuation_curves(predicted_daily)
    period_curves = curves["period_curves"]

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match_score": match_score,
        "category_influence": category_influence,
        "category_factor": category_factor,
        "in_store_conversion": in_store_conversion,
        "price_factor": price_factor,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "subsidy_demand_uplift": subsidy_uplift,
        "order_conversion": order_conversion,
        "effective_unit_price": effective_price,
        "predicted_daily_orders": predicted_daily,
        "predicted_monthly_orders": predicted_daily * DAYS_PER_MONTH,
        "weekday_orders": period_curves["weekday"],
        "weekend_orders": period_curves["weekend"],
        "holiday_orders": period_curves["holiday"],
        "period_order_curves": period_curves,
        "weekly_profile": curves["weekly_profile"],
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict daily orders using the default subsidy, elasticity and category settings."""
    return simulate_orders(project)
