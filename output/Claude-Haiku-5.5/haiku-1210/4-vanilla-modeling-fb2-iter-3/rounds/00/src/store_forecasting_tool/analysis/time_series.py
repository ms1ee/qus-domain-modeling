"""Simplified STL-style (seasonal-trend) decomposition using pandas."""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7) -> Dict[str, List[float]]:
    """Decompose a positive series multiplicatively into trend, seasonal and remainder.

    Trend: centred moving average over one full period.
    Seasonal: mean detrended ratio per position in the cycle, normalised to mean 1.
    Remainder: what is left after removing trend and seasonality.
    """
    data = [float(v) for v in values]
    n = len(data)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    series = pd.Series(data, dtype=float)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    safe_trend = trend.where(trend.abs() > 1e-12, 1.0)
    ratio = series / safe_trend

    positions = [i % period for i in range(n)]
    seasonal = ratio.groupby(positions).mean().reindex(range(period)).fillna(1.0)
    seasonal_mean = float(seasonal.mean())
    if seasonal_mean > 1e-12:
        seasonal = seasonal / seasonal_mean
    else:
        seasonal = pd.Series([1.0] * period)

    seasonal_full = pd.Series([float(seasonal.iloc[p]) for p in positions], index=series.index)
    remainder = series / (safe_trend * seasonal_full)

    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "remainder": [float(v) for v in remainder.fillna(1.0).tolist()],
    }
