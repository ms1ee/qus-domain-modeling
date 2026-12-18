"""STL-style seasonal-trend decomposition (standard library + pandas only).

The implementation follows the STL idea: a centered moving-average trend,
seasonal components obtained by averaging detrended values per position in
the cycle, and a remainder. It is a simplified (non-iterative, non-loess)
variant suitable for weekly demand cycles.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    trend = series.rolling(window=period, center=True, min_periods=period).mean()
    if period % 2 == 0:
        trend = trend.rolling(window=2, center=True, min_periods=2).mean()
    trend = trend.interpolate(limit_direction="both")

    detrended = series - trend
    pattern: List[float] = []
    for i in range(period):
        part = detrended.iloc[i::period].dropna()
        pattern.append(float(part.mean()) if len(part) else 0.0)
    center = sum(pattern) / period
    pattern = [p - center for p in pattern]

    seasonal = [pattern[i % period] for i in range(n)]
    remainder = [float(series.iloc[i] - trend.iloc[i] - seasonal[i]) for i in range(n)]
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": seasonal,
        "remainder": remainder,
    }
