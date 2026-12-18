"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

# Exposure multipliers by business district type (location factor).
LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport hub": 1.25,
    "commercial": 1.20,
    "business district": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "campus": 0.95,
    "community": 0.90,
}
DEFAULT_LOCATION_EXPOSURE_FACTOR = 1.0
BASE_ORDER_CONVERSION_RATE = 0.70
CATEGORY_MATCH_FLOOR = 0.85
CATEGORY_MATCH_SPAN = 0.30
MAX_SUBSIDY_RATE = 0.95


def location_exposure_factor(business_circle_type: str) -> float:
    key = (business_circle_type or "").strip().lower()
    if key in LOCATION_EXPOSURE_FACTORS:
        return LOCATION_EXPOSURE_FACTORS[key]
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in key:
            return factor
    return DEFAULT_LOCATION_EXPOSURE_FACTOR


def calculate_exposure(project: Project) -> float:
    """Stage 1: exposure = passing traffic x location factor."""
    return project.daily_customers * location_exposure_factor(project.business_circle_type)


def category_match_score(project: Project) -> float:
    """Category match based on portfolio diversity, scaled by the category influence factor."""
    shares = project.normalized_categories()
    factor = project.category_influence_factor
    n = len(shares)
    if n == 0:
        return 1.0 * factor
    if n == 1:
        diversity = 0.0
    else:
        entropy = -sum(s * math.log(s) for s in shares.values() if s > 0)
        diversity = entropy / math.log(n)
    return (CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * diversity) * factor


def price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand uplift from a platform subsidy: (1 - s) ** (-elasticity)."""
    s = min(max(float(subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    return (1.0 - s) ** (-float(elasticity))


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Run the two-tier order forecasting model and the STL fluctuation curves."""
    exposure = calculate_exposure(project)
    location_factor = location_exposure_factor(project.business_circle_type)
    category_match = category_match_score(project)
    in_store_visitors = exposure * project.conversion_rate * category_match

    subsidy = min(max(project.platform_subsidy_rate, 0.0), MAX_SUBSIDY_RATE)
    uplift = price_demand_multiplier(subsidy, project.price_elasticity)
    order_conversion = min(1.0, BASE_ORDER_CONVERSION_RATE * uplift)

    average_orders = in_store_visitors * order_conversion
    effective_price = project.avg_item_price * (1.0 - subsidy)
    curves = build_fluctuation_curves(average_orders)

    return {
        "exposure_visitors": exposure,
        "location_exposure_factor": location_factor,
        "category_match_score": category_match,
        "in_store_visitors": in_store_visitors,
        "in_store_conversion_rate": project.conversion_rate,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "demand_uplift_from_subsidy": uplift,
        "effective_item_price": effective_price,
        "predicted_daily_orders": average_orders,
        "fluctuation_curve": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "holiday_factor": curves["holiday_factor"],
        "daily_profile": curves["daily_profile"],
        "daily_orders": curves["daily_orders"],
    }
