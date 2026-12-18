"""Order volume fluctuation curves built with an STL-style decomposition.

The statsmodels package is not available, so this module implements a compact
version of the STL procedure (inner loop of cycle-subseries smoothing, low-pass
filtering and loess-substitute trend smoothing with moving averages).
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

PERIOD_WEEKDAY = "weekday"
PERIOD_WEEKEND = "weekend"
PERIOD_HOLIDAY = "holiday"

SERIES_DAYS = 182            # 26 weeks of daily observations, day 0 is a Monday
HOLIDAY_CYCLE_DAYS = 91      # a holiday block recurs every 13 weeks
HOLIDAY_LENGTH_DAYS = 3
WEEKEND_UPLIFT = 1.25
HOLIDAY_UPLIFT = 1.45
SEASONAL_WOBBLE = 0.03


def _odd(value: int) -> int:
    value = max(1, int(value))
    return value if value % 2 == 1 else value + 1


def _rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if window <= 1 or arr.size == 0:
        return arr.copy()
    return pd.Series(arr).rolling(window=int(window), center=True, min_periods=1).mean().to_numpy()


def stl_decompose(
    values,
    period: int = 7,
    trend_window: Optional[int] = None,
    seasonal_window: int = 7,
    inner_iterations: int = 3,
) -> Dict[str, np.ndarray]:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if period < 2 or n < 2 * period:
        raise ValueError("Series is too short for the requested STL period.")

    if trend_window is None:
        trend_window = _odd(2 * period + 1)
    smooth_window = _odd(max(3, seasonal_window))

    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(inner_iterations):
        detrended = y - trend

        # Step 1: cycle-subseries smoothing
        cycle = np.empty(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = _rolling_mean(detrended[idx], smooth_window)

        # Step 2: low-pass filter of the cycle-subseries
        low = _rolling_mean(cycle, period)
        low = _rolling_mean(low, period)
        low = _rolling_mean(low, 3)

        # Step 3: seasonal component is the detrended cycle without its low-frequency part
        seasonal = cycle - low
        seasonal = seasonal - float(np.mean(seasonal))

        # Step 4: trend from the deseasonalised series
        deseasonalized = y - seasonal
        trend = _rolling_mean(deseasonalized, trend_window)

    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _day_type(day_index: int) -> str:
    if day_index % HOLIDAY_CYCLE_DAYS < HOLIDAY_LENGTH_DAYS:
        return PERIOD_HOLIDAY
    if day_index % 7 in (5, 6):
        return PERIOD_WEEKEND
    return PERIOD_WEEKDAY


def build_synthetic_demand_series(days: int = SERIES_DAYS) -> Tuple[np.ndarray, List[str]]:
    """Build a normalised daily demand series with weekday, weekend and holiday patterns."""
    values = np.empty(days)
    day_types: List[str] = []
    for t in range(days):
        day_type = _day_type(t)
        multiplier = 1.0
        if day_type == PERIOD_WEEKEND:
            multiplier = WEEKEND_UPLIFT
        elif day_type == PERIOD_HOLIDAY:
            multiplier = HOLIDAY_UPLIFT
        wobble = 1.0 + SEASONAL_WOBBLE * math.sin(2.0 * math.pi * t / HOLIDAY_CYCLE_DAYS)
        values[t] = multiplier * wobble
        day_types.append(day_type)
    return values, day_types


@lru_cache(maxsize=1)
def _cached_curves() -> Tuple[Tuple[str, float], ...]:
    series, day_types = build_synthetic_demand_series()
    decomposition = stl_decompose(series, period=7)
    fitted = decomposition["trend"] + decomposition["seasonal"]
    types = np.array(day_types)

    fitted_mean = float(np.mean(fitted))
    raw_mean = float(np.mean(series))

    weekday_factor = float(np.mean(fitted[types == PERIOD_WEEKDAY])) / fitted_mean
    weekend_factor = float(np.mean(fitted[types == PERIOD_WEEKEND])) / fitted_mean
    holiday_factor = float(np.mean(series[types == PERIOD_HOLIDAY])) / raw_mean

    return (
        (PERIOD_WEEKDAY, round(weekday_factor, 4)),
        (PERIOD_WEEKEND, round(weekend_factor, 4)),
        (PERIOD_HOLIDAY, round(holiday_factor, 4)),
    )


def compute_volume_fluctuation_curves() -> Dict[str, float]:
    """Return daily volume factors (relative to the average day) for each period type."""
    return dict(_cached_curves())
