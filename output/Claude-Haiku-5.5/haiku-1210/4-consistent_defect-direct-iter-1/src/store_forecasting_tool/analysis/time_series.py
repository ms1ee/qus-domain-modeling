"""Simplified STL-style (seasonal-trend decomposition) routines built on pandas."""
from __future__ import annotations

from typing import List, Sequence

import pandas as pd


def _odd(window: int) -> int:
    return window if window % 2 == 1 else window + 1


def _moving_average(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=_odd(window), center=True, min_periods=1).mean()


def _smooth_cycle_subseries(detrended: pd.Series, period: int, window: int) -> pd.Series:
    """Smooth each cycle-subseries (same position in the period) and centre the result."""
    smoothed = pd.Series(0.0, index=detrended.index)
    for position in range(period):
        positions = detrended.index[position::period]
        subseries = detrended.loc[positions]
        width = max(1, min(window, len(subseries)))
        width = width if width % 2 == 1 else max(1, width - 1)
        smoothed.loc[positions] = (
            subseries.rolling(window=width, center=True, min_periods=1).mean().values
        )
    position_means = [float(smoothed.iloc[p::period].mean()) for p in range(period)]
    centre = sum(position_means) / period
    return smoothed - centre


def stl_decompose(
    values: Sequence[float],
    period: int = 7,
    iterations: int = 3,
    seasonal_window: int = 7,
) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and remainder components.

    Uses an iterative loess-like scheme: seasonal components come from smoothing
    cycle-subseries, and the trend from a centred moving average of the
    deseasonalised series.
    """
    if period < 2:
        raise ValueError("period must be at least 2.")
    series = pd.Series(list(values), dtype=float)
    if len(series) < 2 * period:
        raise ValueError("series must contain at least two full periods.")

    trend = pd.Series(float(series.mean()), index=series.index)
    seasonal = pd.Series(0.0, index=series.index)
    for _ in range(iterations):
        seasonal = _smooth_cycle_subseries(series - trend, period, seasonal_window)
        trend = _moving_average(series - seasonal, period)
    remainder = series - trend - seasonal
    return pd.DataFrame(
        {"observed": series, "trend": trend, "seasonal": seasonal, "resid": remainder}
    )


def weekly_profile(values: Sequence[float], period: int = 7) -> List[float]:
    """Return a normalised (mean = 1) weekly fluctuation profile from STL components."""
    result = stl_decompose(values, period=period)
    level = float(result["trend"].mean())
    raw = []
    for position in range(period):
        seasonal_mean = float(result["seasonal"].iloc[position::period].mean())
        raw.append(max(level + seasonal_mean, 0.0))
    average = sum(raw) / period
    if average <= 0:
        return [1.0] * period
    return [value / average for value in raw]
