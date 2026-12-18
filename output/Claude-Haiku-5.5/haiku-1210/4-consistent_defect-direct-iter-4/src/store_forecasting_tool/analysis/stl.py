"""Simplified STL (Seasonal-Trend decomposition using moving averages).

The decomposition alternates between a cycle-subseries seasonal estimate and a
centered moving-average trend, which is the core idea of STL without the
robustness loop.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def stl_decompose(series: Any, period: int = 7, inner_iterations: int = 5) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and remainder components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    y = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(y)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    positions = pd.Series([i % period for i in range(n)], dtype=int)
    trend = y.rolling(period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=y.index)

    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = detrended.groupby(positions).mean()
        cycle = cycle - cycle.mean()
        seasonal = positions.map(cycle).astype(float)
        deseasonal = y - seasonal
        trend = deseasonal.rolling(period, center=True, min_periods=1).mean()

    remainder = y - trend - seasonal
    return pd.DataFrame(
        {
            "observed": y,
            "trend": trend,
            "seasonal": seasonal,
            "remainder": remainder,
        }
    )
