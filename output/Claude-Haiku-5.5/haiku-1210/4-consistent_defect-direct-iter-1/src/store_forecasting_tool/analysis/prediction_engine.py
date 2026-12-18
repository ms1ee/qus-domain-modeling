"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping

from ..core.project_models import Project
from .time_series import weekly_profile

DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Exposure multipliers by business district type (location factor).
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.10,
    "residential": 1.00,
    "university": 1.15,
    "tourist": 1.25,
    "transport hub": 1.30,
    "community": 0.95,
    "industrial": 0.85,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_IN_STORE_CONVERSION = 0.45
CATEGORY_MATCH_MIN = 0.8
CATEGORY_MATCH_MAX = 1.2
HOLIDAY_UPLIFT = 1.35
# Day-of-week demand pattern used to build the synthetic history for STL.
DAY_OF_WEEK_PATTERN = (0.92, 0.93, 0.95, 1.00, 1.10, 1.20, 1.10)
HISTORY_WEEKS = 4


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: Mapping[str, float]) -> float:
    """In-store conversion multiplier from category balance (entropy-based, 0.8-1.2)."""
    ratios = [float(r) for r in categories.values() if float(r) > 0]
    if len(ratios) <= 1:
        return CATEGORY_MATCH_MIN
    total = sum(ratios)
    entropy = -sum((r / total) * math.log(r / total) for r in ratios)
    balance = entropy / math.log(len(ratios))
    return CATEGORY_MATCH_MIN + (CATEGORY_MATCH_MAX - CATEGORY_MATCH_MIN) * balance


def _synthetic_history(base: float, weeks: int = HISTORY_WEEKS) -> List[float]:
    days = 7 * weeks
    return [base * DAY_OF_WEEK_PATTERN[day % 7] for day in range(days)]


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and weekday/weekend/holiday fluctuation."""
    location = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * location

    category_match = category_match_factor(project.categories)
    in_store = _clamp(
        BASE_IN_STORE_CONVERSION * category_match * float(project.category_influence_factor),
        0.0,
        1.0,
    )

    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, 1.0)
    subsidized_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    price_uplift = 1.0 + float(project.price_elasticity) * subsidy
    order_conversion = _clamp(float(project.conversion_rate) * price_uplift, 0.0, 1.0)

    base_orders = exposure * in_store * order_conversion

    profile = weekly_profile(_synthetic_history(base_orders))
    curve = [base_orders * value for value in profile]
    weekday_orders = sum(curve[:5]) / 5.0
    weekend_orders = sum(curve[5:]) / 2.0
    holiday_orders = base_orders * HOLIDAY_UPLIFT

    return {
        "exposure": exposure,
        "location_factor": location,
        "category_match_factor": category_match,
        "in_store_conversion": in_store,
        "order_conversion": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": float(project.price_elasticity),
        "price_uplift": price_uplift,
        "category_influence_factor": float(project.category_influence_factor),
        "subsidized_unit_price": subsidized_unit_price,
        "daily_orders": base_orders,
        "weekly_labels": list(DAY_LABELS),
        "weekly_fluctuation_curve": curve,
        "period_orders": {
            "weekday": weekday_orders,
            "weekend": weekend_orders,
            "holiday": holiday_orders,
        },
    }
