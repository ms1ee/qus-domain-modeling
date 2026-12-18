"""Seasonal-trend decomposition (STL-style) for order volume fluctuation curves.

This is a dependency-free STL-style decomposition built on pandas moving
averages: a centered moving average of one seasonal period gives the trend,
and the seasonal component is the centred mean of the detrended values at
each position within the cycle. The procedure is iterated to refine the
components.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


DECOMPOSITION_METHOD = "STL (seasonal-trend decomposition with moving averages)"
WEEKLY_PATTERN: List[float] = [0.85, 0.85, 0.90, 0.95, 1.10, 1.25, 1.20]
HISTORY_WEEKS = 4
HOLIDAY_UPLIFT = 1.3


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, object]:
    """Decompose a series into trend, seasonal and residual components."""
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    positions = pd.Series([i % period for i in range(n)], index=series.index)
    seasonal = pd.Series(0.0, index=series.index)
    trend = pd.Series(float(series.mean()), index=series.index)

    for _ in range(iterations):
        trend = (series - seasonal).rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = positions.map(cycle_means).astype(float)

    residual = series - trend - seasonal
    return {
        "method": DECOMPOSITION_METHOD,
        "period": period,
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }


def build_weekly_fluctuation(
    base_daily_orders: float,
    pattern: Sequence[float] = WEEKLY_PATTERN,
    weeks: int = HISTORY_WEEKS,
    holiday_uplift: float = HOLIDAY_UPLIFT,
) -> Dict[str, object]:
    """Build weekday, weekend and holiday order fluctuation curves.

    A synthetic multi-week order history is generated from the average daily
    order volume and the weekly demand pattern, decomposed with STL, and the
    resulting day-of-week profile is rescaled so its mean equals the average
    daily order volume.
    """
    base = max(0.0, float(base_daily_orders))
    period = len(pattern)
    history = [base * float(pattern[i % period]) for i in range(period * weeks)]
    decomposition = stl_decompose(history, period=period)
    seasonal = decomposition["seasonal"]

    raw_profile = [base + seasonal[position] for position in range(period)]
    raw_mean = sum(raw_profile) / period
    if raw_mean > 0 and base > 0:
        scale = base / raw_mean
        profile = [max(0.0, value) * scale for value in raw_profile]
    else:
        profile = [0.0] * period

    weekday_values = profile[:5]
    weekend_values = profile[5:7]
    holiday_values = [value * holiday_uplift for value in weekend_values]
    return {
        "method": DECOMPOSITION_METHOD,
        "daily_profile": profile,
        "weekday": weekday_values,
        "weekend": weekend_values,
        "holiday": holiday_values,
    }
