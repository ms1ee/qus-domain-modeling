"""Order volume forecasting engine.

Conversion chain:
    exposed customers   = daily customers x exposure rate (location factor)
    in-store customers  = exposed customers x in-store conversion rate
                          (conversion rate x category match factor)
    orders              = in-store customers x order conversion rate
                          (base order conversion x price-elasticity lift
                           from the platform subsidy)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Mapping

from ..core.project_models import Project
from .time_series import compute_fluctuation_curves

BASE_EXPOSURE_RATE = 0.60
BASE_ORDER_CONVERSION_RATE = 0.80
MAX_RATE = 1.0

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "core": 1.20,
    "tourist": 1.15,
    "commercial": 1.10,
    "university": 1.05,
    "office": 1.00,
    "residential": 0.90,
    "suburban": 0.80,
}


@dataclass
class ForecastSettings:
    """Adjustable forecasting parameters (used by the CLI)."""

    platform_subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    default_category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    category_influence: Dict[str, float] = field(default_factory=dict)


SETTINGS = ForecastSettings()


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type."""
    key = str(business_circle_type).strip().lower().replace(" ", "_")
    return LOCATION_EXPOSURE_FACTORS.get(key, 1.0)


def category_match_factor(categories: Mapping[str, float], settings: ForecastSettings = SETTINGS) -> float:
    """Proportion-weighted average of category influence factors."""
    total = sum(categories.values())
    if total <= 0:
        return settings.default_category_influence
    weighted = sum(
        ratio * settings.category_influence.get(name, settings.default_category_influence)
        for name, ratio in categories.items()
    )
    return weighted / total


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and period-specific volume fluctuations."""
    settings = SETTINGS

    location_factor = location_exposure_factor(project.business_circle_type)
    exposure_rate = min(MAX_RATE, BASE_EXPOSURE_RATE * location_factor)
    exposed_customers = project.daily_customers * exposure_rate

    category_factor = category_match_factor(project.categories, settings)
    in_store_rate = min(MAX_RATE, project.conversion_rate * category_factor)

    subsidy = max(0.0, float(settings.platform_subsidy_rate))
    elasticity = float(settings.price_elasticity)
    order_rate = min(MAX_RATE, BASE_ORDER_CONVERSION_RATE * (1.0 + elasticity * subsidy))
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    base_orders = exposed_customers * in_store_rate * order_rate

    curves = compute_fluctuation_curves(base_orders)
    daily_factors = curves["daily"]

    return {
        "location_exposure_factor": location_factor,
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "in_store_conversion_rate": in_store_rate,
        "category_influence_factor": category_factor,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": base_orders,
        "volume_fluctuation": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "period_daily_orders": {
            "weekday": base_orders * curves["weekday"],
            "weekend": base_orders * curves["weekend"],
            "holiday": base_orders * curves["holiday"],
        },
        "weekly_daily_orders": [base_orders * factor for factor in daily_factors],
    }
