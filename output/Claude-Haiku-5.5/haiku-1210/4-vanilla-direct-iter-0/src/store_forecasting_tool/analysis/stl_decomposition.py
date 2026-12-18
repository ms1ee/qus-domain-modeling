"""A compact STL-style (Seasonal-Trend decomposition using Loess-like smoothing) routine.

The implementation follows the STL inner loop: cycle-subseries smoothing for the
seasonal component, moving-average low-pass filtering of the deseasonalised series
for the trend, and the residual as the remainder.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2.")
    if n < 2 * period:
        raise ValueError("At least two full periods are required for decomposition.")

    phase = pd.Series(range(n)) % period
    trend = pd.Series(0.0, index=series.index)
    seasonal = pd.Series(0.0, index=series.index)

    for _ in range(max(1, inner_iterations)):
        detrended = series - trend
        cycle_means = detrended.groupby(phase).mean()
        seasonal = phase.map(cycle_means).astype(float)
        seasonal = seasonal - seasonal.mean()
        deseasonal = series - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=period, center=True, min_periods=1).mean()

    residual = series - trend - seasonal
    return {
        "observed": series.tolist(),
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
    }
