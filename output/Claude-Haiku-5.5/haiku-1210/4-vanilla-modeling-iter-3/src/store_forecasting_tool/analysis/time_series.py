"""STL-style time-series decomposition and period-based order volume curves."""

from __future__ import annotations

from typing import Sequence

import pandas as pd

from ..core.config import HISTORY_WEEKS, HOLIDAY_FACTOR, HOLIDAY_LENGTH, WEEKDAY_FACTORS

SEASON_LENGTH = 7
DECOMPOSITION_METHOD = "STL"


def _centered_moving_average(values: Sequence[float], window: int) -> list[float]:
    series = pd.Series(list(values), dtype=float)
    return series.rolling(window=window, center=True, min_periods=1).mean().tolist()


def stl_decompose(values: Sequence[float], period: int = SEASON_LENGTH, iterations: int = 2) -> dict:
    """Decompose a series into trend, seasonal and remainder components (STL-style).

    The robust inner loop of classic STL is simplified: the trend is a centered
    moving average and the seasonal component is the cycle-position mean of the
    detrended series, re-estimated for a few iterations.
    """
    y = [float(value) for value in values]
    n = len(y)
    if period < 2:
        raise ValueError("Seasonal period must be at least 2.")
    if n < 2 * period:
        raise ValueError("At least two full seasonal cycles are required for decomposition.")

    trend_window = 2 * period + 1
    trend = _centered_moving_average(y, trend_window)
    cycle_means = [0.0] * period
    seasonal = [0.0] * n

    for _ in range(iterations):
        detrended = [y[i] - trend[i] for i in range(n)]
        cycle_means = []
        for position in range(period):
            subseries = detrended[position::period]
            cycle_means.append(sum(subseries) / len(subseries))
        center = sum(cycle_means) / period
        cycle_means = [mean - center for mean in cycle_means]
        seasonal = [cycle_means[i % period] for i in range(n)]
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalized, trend_window)

    remainder = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "remainder": remainder,
        "seasonal_profile": cycle_means,
    }


def _curve(period_type: str, values: list[float], scale: float) -> dict:
    return {
        "periodType": period_type,
        "decompositionMethod": DECOMPOSITION_METHOD,
        "volumeValues": [round(value * scale, 2) for value in values],
    }


def build_period_volume_curves(base_daily_orders: float) -> dict:
    """Build order volume fluctuation curves for weekdays, weekends and holidays.

    A synthetic regular-week history is generated from the base daily orders and
    decomposed with STL. The weekly profile is then turned into period curves and
    rescaled so that the weekly average equals the base daily orders.
    """
    base = max(float(base_daily_orders), 0.0)
    history = [base * WEEKDAY_FACTORS[day % SEASON_LENGTH] for day in range(HISTORY_WEEKS * SEASON_LENGTH)]
    decomposition = stl_decompose(history)
    profile = decomposition["seasonal_profile"]
    level = sum(decomposition["trend"]) / len(decomposition["trend"])

    weekday = [level + profile[day] for day in range(5)]
    weekend = [level + profile[day] for day in (5, 6)]
    holiday = [(level + profile[5 + (index % 2)]) * HOLIDAY_FACTOR for index in range(HOLIDAY_LENGTH)]

    weekly_mean = (sum(weekday) + sum(weekend)) / 7.0
    scale = base / weekly_mean if weekly_mean > 0 else 0.0

    return {
        "weekday": _curve("weekday", weekday, scale),
        "weekend": _curve("weekend", weekend, scale),
        "holiday": _curve("holiday", holiday, scale),
        "seasonal_profile": [round(value * scale, 4) for value in profile],
    }
