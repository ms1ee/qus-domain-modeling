"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)
Weekday / weekend / holiday fluctuation curves are produced by STL decomposition
of a deterministic synthetic 8-week demand history.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Mapping

from .stl import stl_decompose

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.00,
    "business district": 1.00,
    "office": 0.95,
    "mall": 1.05,
    "tourist": 1.10,
    "transport hub": 1.20,
    "university": 0.90,
    "community": 0.85,
    "residential": 0.80,
}
DEFAULT_EXPOSURE_FACTOR = 0.90
BASE_IN_STORE_CONVERSION = 0.30
HISTORY_WEEKS = 8
HOLIDAY_DAYS = (14, 15, 16, 42, 43)
DEFAULT_HOLIDAY_UPLIFT = 1.40
WEEKLY_PATTERN = (0.90, 0.88, 0.92, 0.98, 1.15, 1.25, 1.12)  # Mon..Sun
WEEKDAY_POSITIONS = (0, 1, 2, 3, 4)
WEEKEND_POSITIONS = (5, 6)
RANDOM_SEED = 20240501


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_EXPOSURE_FACTOR)


def category_match_score(categories: Mapping[str, float], influence_factor: float) -> float:
    """Category match multiplier: diversified menus convert better; scaled by influence factor."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return 0.85 * influence_factor
    herfindahl = sum((v / total) ** 2 for v in values)
    diversity = 1.0 - herfindahl
    return (0.85 + 0.30 * diversity) * influence_factor


def _synthetic_history(average_orders: float, rng: random.Random) -> List[float]:
    history: List[float] = []
    for day in range(HISTORY_WEEKS * 7):
        base = average_orders * WEEKLY_PATTERN[day % 7]
        if day in HOLIDAY_DAYS:
            base *= DEFAULT_HOLIDAY_UPLIFT
        noise = 1.0 + rng.gauss(0.0, 0.03)
        history.append(max(base * noise, 0.0))
    return history


def decompose_demand(average_orders: float) -> Dict[str, Any]:
    """Run STL decomposition and build weekday / weekend / holiday demand curves."""
    if average_orders <= 0 or not math.isfinite(average_orders):
        return {
            "seasonal_indices": [1.0] * 7,
            "holiday_factor": 1.0,
            "weekday": [0.0] * 5,
            "weekend": [0.0] * 2,
            "holiday": [0.0] * 7,
        }

    rng = random.Random(RANDOM_SEED)
    history = _synthetic_history(average_orders, rng)
    trend, seasonal, _ = stl_decompose(history, period=7)
    n = len(history)

    mean_trend = sum(trend) / n
    raw_indices = [1.0 + seasonal[day] / mean_trend for day in range(7)]
    mean_raw = sum(raw_indices) / 7.0
    indices = [value / mean_raw for value in raw_indices]

    holiday_ratios: List[float] = []
    regular_ratios: List[float] = []
    for i in range(n):
        if trend[i] <= 0:
            continue
        ratio = (history[i] - seasonal[i]) / trend[i]
        if i in HOLIDAY_DAYS:
            holiday_ratios.append(ratio)
        else:
            regular_ratios.append(ratio)
    if holiday_ratios and regular_ratios and sum(regular_ratios) > 0:
        holiday_factor = (sum(holiday_ratios) / len(holiday_ratios)) / (
            sum(regular_ratios) / len(regular_ratios)
        )
    else:
        holiday_factor = DEFAULT_HOLIDAY_UPLIFT

    return {
        "seasonal_indices": [round(v, 4) for v in indices],
        "holiday_factor": round(holiday_factor, 4),
        "weekday": [round(average_orders * indices[d], 2) for d in WEEKDAY_POSITIONS],
        "weekend": [round(average_orders * indices[d], 2) for d in WEEKEND_POSITIONS],
        "holiday": [round(average_orders * indices[d] * holiday_factor, 2) for d in range(7)],
    }


def predict_daily_orders(project: Any) -> dict:
    """Predict average daily orders with the three-tier conversion model and demand curves."""
    exposure_factor = location_exposure_factor(project.business_circle_type)
    exposed_customers = float(project.daily_customers) * exposure_factor

    match_score = category_match_score(project.categories, float(project.category_influence_factor))
    in_store_rate = _clamp(BASE_IN_STORE_CONVERSION * match_score, 0.0, 1.0)
    visitors = exposed_customers * in_store_rate

    subsidy_rate = float(project.subsidy_rate)
    elasticity = float(project.price_elasticity)
    demand_uplift = 1.0 + elasticity * subsidy_rate
    subsidized_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    order_conversion = _clamp(float(project.conversion_rate) * demand_uplift, 0.0, 1.0)

    average_orders = visitors * order_conversion
    decomposition = decompose_demand(average_orders)

    return {
        "exposure_rate": exposure_factor,
        "exposed_customers": exposed_customers,
        "category_match_score": match_score,
        "in_store_conversion_rate": in_store_rate,
        "visitors_per_day": visitors,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_demand_uplift": demand_uplift,
        "subsidized_unit_price": subsidized_price,
        "average_daily_orders": average_orders,
        "predicted_daily_orders": average_orders,
        "seasonal_indices": decomposition["seasonal_indices"],
        "holiday_factor": decomposition["holiday_factor"],
        "demand_curves": {
            "weekday": decomposition["weekday"],
            "weekend": decomposition["weekend"],
            "holiday": decomposition["holiday"],
        },
    }
