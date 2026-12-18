"""STL-style time series decomposition and period-specific demand curves.

The decomposition follows the STL idea (trend + seasonal + residual, obtained by
iterative smoothing) using pandas only. The reference demand history is built
from the weekly demand profile and holiday uplift, so the seasonal indices give
weekday, weekend and holiday fluctuation curves.
"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd

PERIOD_DAYS = 7
HISTORY_WEEKS = 8
# Relative demand by day of week, Monday through Sunday (modeled profile).
WEEKDAY_PROFILE = (0.92, 0.93, 0.95, 1.00, 1.12, 1.28, 1.20)
# Days (0-based within the reference horizon) treated as a holiday period.
HOLIDAY_DAY_OFFSETS = (21, 22, 23)
HOLIDAY_UPLIFT = 1.35
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _centered_moving_average(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=window, center=True, min_periods=1).mean()


def stl_decompose(values: List[float], period: int = PERIOD_DAYS, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("the series must contain at least two full periods")

    window = period if period % 2 == 1 else period + 1
    positions = pd.Series([i % period for i in range(n)])
    trend = _centered_moving_average(series, window)
    seasonal = pd.Series(0.0, index=series.index)

    for _ in range(iterations):
        detrended = series - trend
        pattern = detrended.groupby(positions).mean()
        pattern = pattern - pattern.mean()
        seasonal = positions.map(pattern).astype(float)
        seasonal.index = series.index
        trend = _centered_moving_average(series - seasonal, window)

    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }


def build_demand_curves(base_daily_orders: float, weeks: int = HISTORY_WEEKS) -> Dict[str, object]:
    """Generate weekday, weekend and holiday order volume curves.

    Returns a dict with ``weekday_orders``, ``weekend_orders``, ``holiday_orders``
    (average daily orders per period type), ``weekly_curve`` (7 daily values,
    Monday first) and ``day_labels``.
    """
    base = max(float(base_daily_orders), 0.0)
    total_days = weeks * PERIOD_DAYS
    holiday_days = sorted(d for d in HOLIDAY_DAY_OFFSETS if d < total_days)

    if base == 0 or not holiday_days:
        zero_curve = [0.0] * PERIOD_DAYS
        return {
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "weekly_curve": zero_curve,
            "day_labels": list(DAY_LABELS),
        }

    holiday_set = set(holiday_days)
    history: List[float] = []
    for day in range(total_days):
        value = base * WEEKDAY_PROFILE[day % PERIOD_DAYS]
        if day in holiday_set:
            value *= HOLIDAY_UPLIFT
        history.append(value)

    decomposed = stl_decompose(history, PERIOD_DAYS)
    fitted = [t + s for t, s in zip(decomposed["trend"], decomposed["seasonal"])]

    normal_days = [d for d in range(total_days) if d not in holiday_set]
    reference = sum(fitted[d] for d in normal_days) / len(normal_days)
    if reference <= 0:
        reference = 1.0
    index = [value / reference for value in fitted]

    def average_index(days: List[int]) -> float:
        if not days:
            return 1.0
        return sum(index[d] for d in days) / len(days)

    weekday_days = [d for d in normal_days if d % PERIOD_DAYS < 5]
    weekend_days = [d for d in normal_days if d % PERIOD_DAYS >= 5]
    weekly_curve = [
        average_index([d for d in normal_days if d % PERIOD_DAYS == dow]) * base
        for dow in range(PERIOD_DAYS)
    ]

    return {
        "weekday_orders": average_index(weekday_days) * base,
        "weekend_orders": average_index(weekend_days) * base,
        "holiday_orders": average_index(holiday_days) * base,
        "weekly_curve": weekly_curve,
        "day_labels": list(DAY_LABELS),
    }
