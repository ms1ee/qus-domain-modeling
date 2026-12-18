"""STL-style seasonal-trend decomposition implemented with pandas.

statsmodels is not an allowed dependency, so this module implements the STL idea
with an iterative moving-average trend and a cycle-subseries seasonal estimate:
the series is split into trend, seasonal and residual components, where the
seasonal component is re-estimated per position within the period over several
iterations.
"""
from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def decompose_series(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, object]:
    """Decompose a positive series multiplicatively.

    Returns a dict with keys ``trend``, ``seasonal``, ``residual`` (lists of the same
    length as ``values``) and ``seasonal_index`` (list of ``period`` values averaging 1).
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype="float64")
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods of data are required")
    if (series <= 0).any():
        raise ValueError("values must be strictly positive for multiplicative decomposition")

    positions = [i % period for i in range(n)]
    seasonal = pd.Series(1.0, index=series.index)
    trend = series.copy()
    index_values = pd.Series([1.0] * period)

    for _ in range(max(1, iterations)):
        deseasonalized = series / seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        ratio = series / trend
        raw = ratio.groupby(positions).mean().reindex(range(period)).fillna(1.0)
        index_values = raw / raw.mean()
        seasonal = pd.Series([float(index_values.iloc[p]) for p in positions], index=series.index)

    residual = series / (trend * seasonal)
    seasonal_index: List[float] = [float(index_values.iloc[i]) for i in range(period)]
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
        "seasonal_index": seasonal_index,
    }
