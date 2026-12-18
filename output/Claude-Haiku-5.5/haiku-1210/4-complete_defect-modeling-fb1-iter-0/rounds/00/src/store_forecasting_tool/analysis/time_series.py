"""Simplified STL-style decomposition and demand fluctuation curves."""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

DAY_TYPES = ("weekday", "weekend", "holiday")
WEEKLY_PROFILE = [0.95, 0.95, 0.97, 1.00, 1.12, 1.25, 1.20]  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.5
HOLIDAY_INTERVAL = 28
HOLIDAY_OFFSET = 14
HISTORY_DAYS = 56

_RAW_HOURLY_SHAPE = [
    0.002, 0.001, 0.001, 0.001, 0.001, 0.002, 0.01, 0.03,
    0.04, 0.035, 0.05, 0.09, 0.12, 0.09, 0.045, 0.03,
    0.035, 0.07, 0.10, 0.105, 0.07, 0.04, 0.02, 0.008,
]
HOURLY_WEIGHTS = [value / sum(_RAW_HOURLY_SHAPE) for value in _RAW_HOURLY_SHAPE]


def _odd_window(period: int) -> int:
    return period if period % 2 == 1 else period + 1


def moving_average(values: List[float], window: int) -> List[float]:
    """Centered moving average with shrinking windows at the edges."""
    half = window // 2
    count = len(values)
    result: List[float] = []
    for i in range(count):
        low = max(0, i - half)
        high = min(count, i + half + 1)
        segment = values[low:high]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: List[float], period: int, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Uses an iterative STL-style procedure: the trend is a centered moving
    average of the de-seasonalized series, and the seasonal component is the
    centered mean of each cycle phase of the detrended series.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    count = len(values)
    if count < 2 * period:
        raise ValueError("at least two full cycles are required")

    window = _odd_window(period)
    trend = moving_average(values, window)
    seasonal = [0.0] * count
    for _ in range(iterations):
        detrended = [value - t for value, t in zip(values, trend)]
        phase_means = []
        for phase in range(period):
            points = detrended[phase::period]
            phase_means.append(sum(points) / len(points))
        centre = sum(phase_means) / period
        phase_means = [mean - centre for mean in phase_means]
        seasonal = [phase_means[i % period] for i in range(count)]
        deseasonal = [value - s for value, s in zip(values, seasonal)]
        trend = moving_average(deseasonal, window)

    residual = [value - t - s for value, t, s in zip(values, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_demand_profile(base_daily_orders: float) -> Tuple[Dict[str, float], Dict[str, List[float]]]:
    """Build day-type multipliers and 24-hour fluctuation curves.

    A synthetic eight-week daily history (weekly seasonality plus periodic
    holidays) is decomposed with STL. The seasonal component gives weekday and
    weekend multipliers; holiday days give the holiday multiplier. Each curve
    distributes the resulting daily order volume over 24 hours.

    Returns ``(multipliers, curves)``.
    """
    series: List[float] = []
    holiday_days: List[int] = []
    for day in range(HISTORY_DAYS):
        is_holiday = day % HOLIDAY_INTERVAL == HOLIDAY_OFFSET
        if is_holiday:
            holiday_days.append(day)
        multiplier = WEEKLY_PROFILE[day % 7] * (HOLIDAY_MULTIPLIER if is_holiday else 1.0)
        noise = 1.0 + 0.02 * math.sin(1.3 * day)
        series.append(multiplier * noise)

    decomposition = stl_decompose(series, 7)
    level = sum(decomposition["trend"]) / len(series)
    weekday_factors: List[float] = []
    for dow in range(7):
        points = decomposition["seasonal"][dow::7]
        weekday_factors.append(1.0 + (sum(points) / len(points)) / level)

    weekday = sum(weekday_factors[:5]) / 5
    weekend = sum(weekday_factors[5:]) / 2
    holiday = sum(series[d] for d in holiday_days) / len(holiday_days) / level

    multipliers = {"weekday": weekday, "weekend": weekend, "holiday": holiday}
    base = float(base_daily_orders)
    curves = {
        day_type: [round(base * mult * weight, 4) for weight in HOURLY_WEIGHTS]
        for day_type, mult in multipliers.items()
    }
    return multipliers, curves
