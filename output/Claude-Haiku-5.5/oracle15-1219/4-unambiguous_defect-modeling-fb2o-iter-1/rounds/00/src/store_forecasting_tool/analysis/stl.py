"""Seasonal-trend decomposition (STL-style) implemented with pandas.

The decomposition follows the STL idea of iteratively separating a series into a
smooth trend, a periodic seasonal component and a residual. Trend smoothing uses
centred moving averages and the seasonal component is estimated per cycle position.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

import pandas as pd


def stl_decompose(
    values: Sequence[float],
    period: int = 7,
    iterations: int = 3,
) -> Tuple[List[float], List[float], List[float]]:
    """Decompose a series into (trend, seasonal, residual) lists."""
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if period < 2 or n < 2 * period:
        raise ValueError("series is too short for the requested seasonal period")

    positions = pd.Series([i % period for i in range(n)], dtype=int)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series([0.0] * n, dtype=float)

    for _ in range(iterations):
        detrended = series - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = positions.map(cycle_means).astype(float)
        deseasonalised = series - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()

    residual = series - trend - seasonal
    return list(trend.astype(float)), list(seasonal.astype(float)), list(residual.astype(float))
