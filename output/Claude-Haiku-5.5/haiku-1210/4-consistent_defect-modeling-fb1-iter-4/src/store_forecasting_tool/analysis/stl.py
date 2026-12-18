"""Simplified STL (Seasonal-Trend decomposition using Loess-style smoothing) built on pandas.

The implementation alternates between:
  1. cycle-subseries smoothing to estimate the seasonal component, and
  2. centered moving-average smoothing over one full period to estimate the trend.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a time series into trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    if len(values) < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    series = pd.Series([float(v) for v in values], dtype=float)
    positions = pd.Series([i % period for i in range(len(series))], index=series.index)

    trend = pd.Series(0.0, index=series.index)
    seasonal = pd.Series(0.0, index=series.index)
    for _ in range(max(1, iterations)):
        detrended = series - trend
        cycle_means = detrended.groupby(positions).mean()
        seasonal = positions.map(cycle_means).astype(float)
        seasonal = seasonal - seasonal.mean()
        deseasonalized = series - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()

    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }
