"""Simplified STL-style (Seasonal-Trend decomposition) for daily order series.

Full STL relies on LOESS smoothing; this implementation uses iterated centered
moving-average trend extraction and cycle-averaged seasonal estimation, which
follows the same decomposition structure (trend + seasonal + residual) using
only pandas.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Returns a dict with keys ``trend``, ``seasonal``, ``residual`` (each a list
    aligned with the input) and ``seasonal_pattern`` (one value per position in
    the cycle, centred on zero).
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError(f"at least {2 * period} observations are required for period {period}")

    positions = [i % period for i in range(n)]
    position_key = pd.Series(positions, index=series.index)
    seasonal = pd.Series(0.0, index=series.index)
    trend = pd.Series(float(series.mean()), index=series.index)
    cycle_means = pd.Series(0.0, index=range(period))

    for _ in range(max(1, iterations)):
        deseasonalized = series - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        cycle_means = detrended.groupby(position_key).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series([float(cycle_means.loc[p]) for p in positions], index=series.index)

    residual = series - trend - seasonal
    pattern = [float(cycle_means.loc[p]) for p in range(period)]
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
        "seasonal_pattern": pattern,
    }
