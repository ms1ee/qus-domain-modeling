"""Order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match and
category influence) -> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import daily_volume_factors

ORDER_CONVERSION_BASE = 0.8
HOLIDAY_UPLIFT = 1.3

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "office": 1.10,
    "residential": 0.90,
    "commercial": 1.20,
    "tourist": 1.15,
    "university": 1.00,
    "transport hub": 1.25,
    "default": 1.00,
}

WEEKLY_PROFILES: Dict[str, list] = {
    "office": [1.15, 1.15, 1.12, 1.12, 1.08, 0.70, 0.60],
    "residential": [0.90, 0.90, 0.92, 0.95, 1.05, 1.20, 1.15],
    "commercial": [0.95, 0.95, 0.98, 1.00, 1.10, 1.20, 1.15],
    "tourist": [0.85, 0.85, 0.90, 0.95, 1.10, 1.30, 1.30],
    "university": [1.05, 1.05, 1.05, 1.05, 1.00, 0.80, 0.80],
    "transport hub": [1.05, 1.05, 1.05, 1.05, 1.05, 0.95, 0.90],
    "default": [1.0] * 7,
}

# Reference category mix used for category matching (main / side / drink).
BENCHMARK_CATEGORY_MIX: Dict[str, float] = {"main": 0.50, "side": 0.30, "drink": 0.20}


def normalize_circle_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text else "default"


def location_exposure_factor(business_circle_type: str) -> float:
    key = normalize_circle_type(business_circle_type)
    return LOCATION_EXPOSURE_FACTORS.get(key, LOCATION_EXPOSURE_FACTORS["default"])


def category_match_score(categories: Dict[str, float]) -> float:
    """Match between the store's category mix and the reference mix (1.0 = perfect)."""
    if not categories:
        return 1.0
    total = sum(v for v in categories.values() if v > 0)
    if total <= 0:
        return 1.0
    mix = {k: max(v, 0.0) / total for k, v in categories.items()}
    keys = set(mix) | set(BENCHMARK_CATEGORY_MIX)
    distance = 0.5 * sum(abs(mix.get(k, 0.0) - BENCHMARK_CATEGORY_MIX.get(k, 0.0)) for k in keys)
    return max(0.5, 1.0 - distance)


def customer_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy discount."""
    return project.avg_item_price * (1.0 - project.subsidy_rate)


def price_response_factor(project: Project) -> float:
    """Order response to the subsidised price under a constant elasticity model."""
    price_ratio = customer_unit_price(project) / project.avg_item_price
    return price_ratio ** (-project.price_elasticity)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and the demand fluctuation curves."""
    circle_key = normalize_circle_type(project.business_circle_type)

    # Step 1: exposure prediction from location factors.
    location_factor = location_exposure_factor(circle_key)
    exposure = project.daily_customers * location_factor

    # Step 2: in-store conversion from category match and category influence.
    category_match = category_match_score(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * category_match * project.category_influence)

    # Step 3: order conversion from price sensitivity.
    price_response = price_response_factor(project)
    order_rate = min(1.0, ORDER_CONVERSION_BASE * price_response)

    daily_orders = exposure * in_store_rate * order_rate

    # Demand fluctuation via STL on a weekly demand pattern.
    profile = WEEKLY_PROFILES.get(circle_key, WEEKLY_PROFILES["default"])
    factors = daily_volume_factors(profile)
    weekday_factor = sum(factors[:5]) / 5.0
    weekend_factor = sum(factors[5:]) / 2.0
    holiday_factor = weekend_factor * HOLIDAY_UPLIFT
    curves = {
        "weekday": {
            "period_type": "weekday",
            "volume_factor": weekday_factor,
            "daily_orders": daily_orders * weekday_factor,
        },
        "weekend": {
            "period_type": "weekend",
            "volume_factor": weekend_factor,
            "daily_orders": daily_orders * weekend_factor,
        },
        "holiday": {
            "period_type": "holiday",
            "volume_factor": holiday_factor,
            "daily_orders": daily_orders * holiday_factor,
        },
    }

    return {
        "exposure_count": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "category_influence": project.category_influence,
        "in_store_conversion_rate": in_store_rate,
        "base_avg_item_price": project.avg_item_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "price_response": price_response,
        "customer_unit_price": customer_unit_price(project),
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": daily_orders,
        "fluctuation_curves": curves,
    }
