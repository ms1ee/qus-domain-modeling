"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)
"""

from __future__ import annotations

import math
from typing import Dict

from ..core.project_models import normalize_circle_type
from .time_series import build_fluctuation_profile

BASE_IN_STORE_CONVERSION = 0.40
BASE_CATEGORY_MATCH = 0.80
CATEGORY_DIVERSITY_BONUS = 0.40
MAX_SUBSIDY_RATE = 0.50

LOCATION_FACTORS = {
    "office": 1.15,
    "commercial": 1.20,
    "residential": 1.00,
    "tourist": 1.10,
    "campus": 0.95,
    "default": 1.00,
}

DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def location_factor_for(circle_type) -> float:
    """Exposure multiplier based on business district type."""
    return LOCATION_FACTORS.get(normalize_circle_type(circle_type), 1.0)


def compute_category_match(categories: Dict[str, float], influence: float) -> float:
    """Category match score: richer category mixes match more diners.

    Uses the normalized entropy of the category proportions (0 = single
    category, 1 = perfectly balanced), scaled by the category influence factor.
    """
    values = [float(v) for v in (categories or {}).values() if float(v) > 0]
    if not values:
        return BASE_CATEGORY_MATCH * influence
    total = sum(values)
    probs = [v / total for v in values]
    if len(probs) == 1:
        diversity = 0.0
    else:
        entropy = -sum(p * math.log(p) for p in probs)
        diversity = entropy / math.log(len(probs))
    return (BASE_CATEGORY_MATCH + CATEGORY_DIVERSITY_BONUS * diversity) * influence


def predict_daily_orders(project) -> dict:
    """Predict average daily orders and the weekly fluctuation profile."""
    location = location_factor_for(project.business_circle_type)
    exposure = float(project.daily_customers) * location

    category_match = compute_category_match(
        project.categories, float(project.category_influence_factor)
    )
    in_store_rate = min(1.0, BASE_IN_STORE_CONVERSION * category_match)

    subsidy = min(max(float(project.platform_subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    elasticity = max(float(project.price_elasticity), 0.0)
    price_ratio = 1.0 - subsidy
    customer_unit_price = float(project.avg_item_price) * price_ratio
    price_multiplier = price_ratio ** (-elasticity)
    order_rate = min(1.0, float(project.conversion_rate) * price_multiplier)

    predicted = exposure * in_store_rate * order_rate

    profile_info = build_fluctuation_profile(project.business_circle_type)
    weekday_factor = float(profile_info["weekday_factor"])
    weekend_factor = float(profile_info["weekend_factor"])
    holiday_factor = float(profile_info["holiday_factor"])
    daily_profile = list(profile_info["daily_profile"])

    return {
        "exposure_visitors": exposure,
        "location_factor": location,
        "category_match_score": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "customer_unit_price": customer_unit_price,
        "price_volume_multiplier": price_multiplier,
        "predicted_daily_orders": predicted,
        "period_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_factor,
        },
        "period_daily_orders": {
            "weekday": predicted * weekday_factor,
            "weekend": predicted * weekend_factor,
            "holiday": predicted * holiday_factor,
        },
        "daily_order_curve": {
            label: predicted * factor for label, factor in zip(DAY_LABELS, daily_profile)
        },
    }
