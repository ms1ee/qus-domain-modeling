"""Order volume forecasting engine.

Prediction chain:
    exposure (location factor x daily customers)
      -> in-store conversion (base conversion x category match)
      -> order conversion (base order conversion x price-elasticity demand uplift
         caused by platform subsidies)
    daily orders = exposure x in-store conversion x order conversion

Fluctuation curves are produced with a seasonal-trend decomposition (STL-style,
multiplicative, period 7) applied to a synthetic daily history that follows the
weekly and holiday pattern.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "mixed": 1.10,
    "tourist": 1.25,
    "residential": 1.00,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.00

BASE_ORDER_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.95

CATEGORY_MATCH_BASE = 0.90
CATEGORY_MATCH_DIVERSITY_WEIGHT = 0.20
CATEGORY_MATCH_MIN = 0.50
CATEGORY_MATCH_MAX = 1.50

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_PATTERN = (0.92, 0.90, 0.95, 1.00, 1.12, 1.25, 1.18)
HOLIDAY_FACTOR = 1.35
HOLIDAY_DAY_INDEXES = frozenset({10, 11, 12, 45})
SYNTHETIC_HISTORY_DAYS = 56
SEASONAL_PERIOD = 7


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(circle_type: str) -> float:
    """Location factor derived from the business district type."""
    return LOCATION_FACTORS.get(str(circle_type).strip().lower(), DEFAULT_LOCATION_FACTOR)


def calculate_category_match(categories: Dict[str, float], influence_factor: float) -> float:
    """Category match score: a more balanced category mix matches demand better.

    The normalised entropy of the category proportions (0 = single category,
    1 = perfectly balanced) raises the match score. The category influence
    factor scales the result to simulate changes in category structure.
    """
    ratios = [r for r in categories.values() if r > 0]
    if len(ratios) <= 1:
        diversity = 0.0
    else:
        total = sum(ratios)
        probabilities = [r / total for r in ratios]
        entropy = -sum(p * math.log(p) for p in probabilities)
        diversity = entropy / math.log(len(probabilities))
    match = (CATEGORY_MATCH_BASE + CATEGORY_MATCH_DIVERSITY_WEIGHT * diversity) * influence_factor
    return _clamp(match, CATEGORY_MATCH_MIN, CATEGORY_MATCH_MAX)


def _centered_moving_average(values: Sequence[float], period: int) -> List[float]:
    """Centered moving average (odd period), edges filled with nearest value."""
    n = len(values)
    half = period // 2
    trend: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        window = values[i - half: i + half + 1]
        trend[i] = sum(window) / len(window)
    computed = [i for i, v in enumerate(trend) if v is not None]
    first, last = computed[0], computed[-1]
    for i in range(first):
        trend[i] = trend[first]
    for i in range(last + 1, n):
        trend[i] = trend[last]
    return [float(v) for v in trend]


def simple_stl_decomposition(
    values: Sequence[float],
    period: int = SEASONAL_PERIOD,
    exclude: Optional[Sequence[bool]] = None,
) -> Dict[str, List[float]]:
    """Multiplicative seasonal-trend decomposition (STL-style).

    trend    : centered moving average over one seasonal period
    seasonal : per-position seasonal index (mean 1), estimated from detrended
               values; positions flagged in ``exclude`` are ignored
    remainder: value / (trend * seasonal)
    """
    series = [float(v) for v in values]
    n = len(series)
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required for decomposition.")
    mask = list(exclude) if exclude is not None else [False] * n

    trend = _centered_moving_average(series, period)
    buckets: List[List[float]] = [[] for _ in range(period)]
    for i, value in enumerate(series):
        if mask[i] or trend[i] <= 0:
            continue
        buckets[i % period].append(value / trend[i])
    raw = [sum(b) / len(b) if b else 1.0 for b in buckets]
    mean_raw = sum(raw) / period
    if mean_raw <= 0:
        mean_raw = 1.0
    seasonal_index = [r / mean_raw for r in raw]
    seasonal = [seasonal_index[i % period] for i in range(n)]

    remainder: List[float] = []
    for i in range(n):
        denominator = trend[i] * seasonal[i]
        remainder.append(series[i] / denominator if denominator > 0 else 1.0)

    return {
        "trend": trend,
        "seasonal": seasonal,
        "remainder": remainder,
        "seasonal_index": seasonal_index,
    }


def build_fluctuation_curves(base_daily_orders: float) -> Dict[str, object]:
    """Order volume fluctuation curves for weekdays, weekends and holidays."""
    base = float(base_daily_orders)
    if base <= 0:
        return {
            "weekday": 0.0,
            "weekend": 0.0,
            "holiday": 0.0,
            "weekly_profile": {day: 0.0 for day in DAY_NAMES},
            "history_days": SYNTHETIC_HISTORY_DAYS,
        }

    raw_pattern: List[float] = []
    holiday_mask: List[bool] = []
    for t in range(SYNTHETIC_HISTORY_DAYS):
        is_holiday = t in HOLIDAY_DAY_INDEXES
        factor = WEEKLY_PATTERN[t % SEASONAL_PERIOD] * (HOLIDAY_FACTOR if is_holiday else 1.0)
        raw_pattern.append(factor)
        holiday_mask.append(is_holiday)

    mean_raw = sum(raw_pattern) / len(raw_pattern)
    history = [base * value / mean_raw for value in raw_pattern]

    decomposition = simple_stl_decomposition(history, SEASONAL_PERIOD, exclude=holiday_mask)
    seasonal_index = decomposition["seasonal_index"]
    holiday_remainders = [
        r for r, is_holiday in zip(decomposition["remainder"], holiday_mask) if is_holiday
    ]
    holiday_index = (
        sum(holiday_remainders) / len(holiday_remainders) if holiday_remainders else 1.0
    )
    weekday_index = sum(seasonal_index[:5]) / 5.0
    weekend_index = sum(seasonal_index[5:]) / 2.0

    return {
        "weekday": round(base * weekday_index, 2),
        "weekend": round(base * weekend_index, 2),
        "holiday": round(base * holiday_index, 2),
        "weekly_profile": {
            DAY_NAMES[i]: round(base * seasonal_index[i], 2) for i in range(SEASONAL_PERIOD)
        },
        "history_days": SYNTHETIC_HISTORY_DAYS,
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and related demand indicators for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = calculate_category_match(
        project.categories, project.category_influence_factor
    )
    in_store_conversion = _clamp(project.conversion_rate * category_match, 0.0, 1.0)

    subsidy_rate = _clamp(project.subsidy_rate, 0.0, 1.0)
    demand_uplift = 1.0 + project.price_elasticity * subsidy_rate
    order_conversion = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * demand_uplift)

    predicted_orders = exposure * in_store_conversion * order_conversion
    effective_unit_price = project.avg_item_price * (1.0 - subsidy_rate)

    return {
        "location_factor": round(location_factor, 4),
        "exposure": round(exposure, 2),
        "category_match": round(category_match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift": round(demand_uplift, 4),
        "order_conversion": round(order_conversion, 4),
        "predicted_daily_orders": round(predicted_orders, 4),
        "list_unit_price": round(project.avg_item_price, 2),
        "effective_unit_price": round(effective_unit_price, 4),
        "fluctuation_curves": build_fluctuation_curves(predicted_orders),
    }
