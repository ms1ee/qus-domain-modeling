"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Dict, List, Mapping, Tuple

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)
from .stl import decompose_series

LOCATION_FACTORS: Mapping[str, float] = {
    "mall": 1.20,
    "shopping mall": 1.20,
    "transport hub": 1.15,
    "commercial": 1.15,
    "office": 1.10,
    "office area": 1.10,
    "tourist": 1.10,
    "school": 1.05,
    "street": 1.00,
    "residential": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.60

WEEKLY_MULTIPLIERS = (0.9, 0.9, 0.9, 0.9, 1.0, 1.2, 1.2)  # Mon..Sun
HOLIDAY_DAY_INDICES = (7, 8, 9)                            # 3-day holiday in a 4-week window
HOLIDAY_MULTIPLIER = 1.4
FLUCTUATION_WEEKS = 4
WEEKDAY_POSITIONS = (0, 1, 2, 3, 4)
WEEKEND_POSITIONS = (5, 6)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: Mapping[str, float], influence: Mapping[str, float]) -> float:
    """Proportion-weighted average of category influence factors (1.0 when neutral)."""
    total = sum(categories.values())
    if total <= 0:
        return DEFAULT_CATEGORY_INFLUENCE
    weighted = sum(
        ratio * float(influence.get(name, DEFAULT_CATEGORY_INFLUENCE))
        for name, ratio in categories.items()
    )
    return weighted / total


def build_volume_curves(base_orders: float) -> Tuple[Dict[str, List[float]], Dict[str, object]]:
    """Generate weekday / weekend / holiday fluctuation curves via decomposition."""
    days = FLUCTUATION_WEEKS * 7
    series: List[float] = []
    for t in range(days):
        if t in HOLIDAY_DAY_INDICES:
            multiplier = HOLIDAY_MULTIPLIER
        else:
            multiplier = WEEKLY_MULTIPLIERS[t % 7]
        series.append(base_orders * multiplier)

    decomposition = decompose_series(series, period=7)
    trend_values = decomposition["trend"]
    trend_level = sum(trend_values) / len(trend_values)
    profile = decomposition["seasonal_profile"]
    residual = decomposition["residual"]
    holiday_effect = sum(residual[t] for t in HOLIDAY_DAY_INDICES) / len(HOLIDAY_DAY_INDICES)

    curves = {
        "weekday": [max(0.0, trend_level + profile[d]) for d in WEEKDAY_POSITIONS],
        "weekend": [max(0.0, trend_level + profile[d]) for d in WEEKEND_POSITIONS],
        "holiday": [
            max(0.0, trend_level + profile[t % 7] + holiday_effect) for t in HOLIDAY_DAY_INDICES
        ],
    }
    summary = {"trend_level": trend_level, "seasonal_profile": list(profile),
               "holiday_effect": holiday_effect}
    return curves, summary


def predict_daily_orders(project) -> Dict[str, object]:
    """Predict average daily orders through the three-tier conversion chain."""
    subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    influence = getattr(project, "category_influence", {}) or {}

    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    match = category_match_factor(project.categories, influence)
    in_store_rate = _clamp(float(project.conversion_rate) * match, 0.0, 1.0)

    # Price elasticity: a subsidy lowers the customer price, lifting order conversion.
    price_uplift = elasticity * subsidy_rate
    order_rate = _clamp(BASE_ORDER_CONVERSION * (1.0 + price_uplift), 0.0, 1.0)

    daily_orders = exposure * in_store_rate * order_rate
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    curves, decomposition = build_volume_curves(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "exposure_prediction": exposure,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "category_match_factor": match,
        "location_factor": loc,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "price_uplift": price_uplift,
        "customer_unit_price": customer_unit_price,
        "volume_curves": curves,
        "decomposition": decomposition,
    }
