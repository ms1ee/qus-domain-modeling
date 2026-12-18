"""Simplified STL-style seasonal-trend decomposition built with pandas only.

The algorithm alternates between a centred moving-average trend estimate
(applied twice for smoothing) and a seasonal estimate obtained by averaging the
detrended values for each position within the period.
"""
from __future__ import annotations

import pandas as pd


def stl_decompose(values, period: int = 7, inner_iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and resid columns (additive)."""
    if period < 2:
        raise ValueError("period must be at least 2")
    y = pd.Series(values, dtype=float).reset_index(drop=True)
    n = len(y)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    positions = pd.Series(range(n), index=y.index) % period
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(0.0, index=y.index)
    for _ in range(max(1, int(inner_iterations))):
        trend = _smooth_trend(y - seasonal, period)
        detrended = y - trend
        seasonal = _smooth_seasonal(detrended, positions)
    resid = y - trend - seasonal
    return pd.DataFrame({"observed": y, "trend": trend, "seasonal": seasonal, "resid": resid})


def _smooth_trend(series: pd.Series, period: int) -> pd.Series:
    first = series.rolling(window=period, center=True, min_periods=1).mean()
    return first.rolling(window=period, center=True, min_periods=1).mean()


def _smooth_seasonal(detrended: pd.Series, positions: pd.Series) -> pd.Series:
    cycle_means = detrended.groupby(positions).transform("mean")
    return cycle_means - cycle_means.mean()
