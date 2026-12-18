"""Simplified STL-style decomposition and weekly fluctuation curves.

The decomposition follows the STL idea (iterated cycle-subseries smoothing
for the seasonal part and a moving-average trend) without external
dependencies. Curves are produced for weekdays, weekends and holidays.
"""

from __future__ import annotations

import random
from typing import Dict, List

PERIOD = 7
HISTORY_WEEKS = 12
HOLIDAY_UPLIFT = 1.35
WEEKDAY_INDEXES = (0, 1, 2, 3, 4)   # Mon..Fri
WEEKEND_INDEXES = (5, 6)            # Sat, Sun
# Typical day-of-week demand pattern (Monday first) used to build synthetic history
SYNTHETIC_DOW_PATTERN = (0.90, 0.92, 0.95, 0.97, 1.10, 1.25, 1.18)


def _moving_average(values: List[float], window: int) -> List[float]:
    """Centered moving average; edges are filled with the nearest available value."""
    n = len(values)
    half = window // 2
    result: List[float] = [float("nan")] * n
    for i in range(half, n - half):
        result[i] = sum(values[i - half:i + half + 1]) / window
    first = next(v for v in result if v == v)
    last = next(v for v in reversed(result) if v == v)
    for i in range(n):
        if result[i] != result[i]:
            result[i] = first if i < half else last
    return result


def stl_decompose(series: List[float], period: int = PERIOD, iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components."""
    if period % 2 == 0:
        raise ValueError("period must be odd")
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods are required")

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [series[i] - trend[i] for i in range(n)]
        cycle_means = []
        for p in range(period):
            cycle = detrended[p::period]
            cycle_means.append(sum(cycle) / len(cycle))
        centre = sum(cycle_means) / period
        cycle_means = [m - centre for m in cycle_means]          # seasonal sums to zero
        seasonal = [cycle_means[i % period] for i in range(n)]
        deseasonalised = [series[i] - seasonal[i] for i in range(n)]
        trend = _moving_average(deseasonalised, period)

    remainder = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def generate_history(average_daily_orders: float, weeks: int = HISTORY_WEEKS, seed: int = 2024) -> List[float]:
    """Build a deterministic synthetic daily order history with weekly seasonality."""
    rng = random.Random(seed)
    return [
        average_daily_orders * SYNTHETIC_DOW_PATTERN[day % PERIOD] * (1 + rng.uniform(-0.02, 0.02))
        for day in range(weeks * PERIOD)
    ]


def _curve(period_type: str, values: List[float], trend: float) -> Dict[str, object]:
    return {
        "periodType": period_type,
        "fluctuationValues": [round(v, 2) for v in values],
        "stlTrendComponent": round(trend, 2),
    }


def build_time_period_curves(average_daily_orders: float) -> Dict[str, Dict[str, object]]:
    """Return order fluctuation curves for weekday, weekend and holiday periods.

    The weekly profile is normalised so its mean equals the average daily order volume.
    """
    if average_daily_orders <= 0:
        zero = [0.0]
        return {
            "weekday": _curve("weekday", [0.0] * 5, 0.0),
            "weekend": _curve("weekend", [0.0] * 2, 0.0),
            "holiday": _curve("holiday", zero, 0.0),
        }

    history = generate_history(average_daily_orders)
    decomposition = stl_decompose(history)
    start = len(history) - PERIOD
    profile = [
        max(0.0, average_daily_orders + decomposition["seasonal"][start + i])
        for i in range(PERIOD)
    ]
    trend_level = sum(decomposition["trend"][-PERIOD:]) / PERIOD

    weekday_values = [profile[i] for i in WEEKDAY_INDEXES]
    weekend_values = [profile[i] for i in WEEKEND_INDEXES]
    weekend_mean = sum(weekend_values) / len(weekend_values)
    holiday_value = weekend_mean * HOLIDAY_UPLIFT

    return {
        "weekday": _curve("weekday", weekday_values, trend_level),
        "weekend": _curve("weekend", weekend_values, trend_level),
        "holiday": _curve("holiday", [holiday_value], trend_level * HOLIDAY_UPLIFT),
    }
