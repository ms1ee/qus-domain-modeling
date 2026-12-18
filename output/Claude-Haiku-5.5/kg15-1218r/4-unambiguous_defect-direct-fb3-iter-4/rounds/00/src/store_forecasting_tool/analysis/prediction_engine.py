"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity, with platform subsidy and elasticity).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..core.project_models import Project, normalize_key
from .time_series import build_fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85
REFERENCE_PRICE = 35.0
PRICE_SENSITIVITY_EXPONENT = 0.5
ORDER_CONVERSION_BOUNDS = (0.05, 0.95)
IN_STORE_CONVERSION_BOUNDS = (0.0, 1.0)
CATEGORY_MATCH_BOUNDS = (0.3, 2.0)

LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.15,
    "transport_hub": 1.20,
    "office": 1.10,
    "campus": 1.05,
    "mixed_use": 1.05,
    "tourist": 1.00,
    "residential": 0.95,
}

CATEGORY_AFFINITY = {
    "set_meal": 1.10,
    "rice_noodle": 1.00,
    "drink": 0.95,
    "snack": 0.90,
    "dessert": 0.95,
}


@dataclass
class ForecastSettings:
    """Adjustable forecast parameters."""

    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

    def validate(self) -> None:
        if not 0.0 <= self.subsidy_rate <= 0.5:
            raise ValueError("subsidy_rate must be within [0, 0.5]")
        if not 0.0 <= self.price_elasticity <= 5.0:
            raise ValueError("price_elasticity must be within [0, 5]")
        if not 0.1 <= self.category_influence_factor <= 3.0:
            raise ValueError("category_influence_factor must be within [0.1, 3]")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type."""
    return LOCATION_EXPOSURE_FACTORS.get(normalize_key(business_circle_type), 1.0)


def category_match_score(categories: Dict[str, float], influence_factor: float) -> float:
    """Category match index (1.0 is neutral) scaled by the influence factor."""
    weights = {k: max(float(v), 0.0) for k, v in categories.items()}
    total = sum(weights.values())
    if total <= 0:
        base = 1.0
    else:
        base = sum(
            v * CATEGORY_AFFINITY.get(normalize_key(k), 1.0) for k, v in weights.items()
        ) / total
    return _clamp(base * influence_factor, *CATEGORY_MATCH_BOUNDS)


def forecast_orders(project: Project, settings: Optional[ForecastSettings] = None) -> Dict[str, Any]:
    """Run the three-tier forecast with the given settings."""
    settings = settings or ForecastSettings()
    settings.validate()

    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = category_match_score(project.categories, settings.category_influence_factor)
    in_store = _clamp(project.conversion_rate * category_match, *IN_STORE_CONVERSION_BOUNDS)

    effective_price = project.avg_item_price * (1.0 - settings.subsidy_rate)
    price_factor = 1.0
    if effective_price > 0:
        price_factor = (REFERENCE_PRICE / effective_price) ** PRICE_SENSITIVITY_EXPONENT
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_factor, *ORDER_CONVERSION_BOUNDS)

    demand_uplift = 1.0 + settings.price_elasticity * settings.subsidy_rate
    daily_orders = exposure * in_store * order_conversion * demand_uplift

    return {
        "predicted_daily_orders": daily_orders,
        "effective_unit_price": effective_price,
        "location_exposure_factor": location_factor,
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion": in_store,
        "order_conversion": order_conversion,
        "demand_uplift": demand_uplift,
        "subsidy_rate": settings.subsidy_rate,
        "price_elasticity": settings.price_elasticity,
        "category_influence_factor": settings.category_influence_factor,
        "fluctuation_curves": build_fluctuation_curves(daily_orders),
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders using the default forecast settings."""
    return forecast_orders(project, ForecastSettings())
