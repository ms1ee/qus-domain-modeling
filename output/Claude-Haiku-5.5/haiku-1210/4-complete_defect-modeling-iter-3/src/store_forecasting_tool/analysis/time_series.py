"""STL-style time series decomposition for weekday / weekend / holiday volume curves.

Only pandas is used (no statsmodels), so the decomposition is a simplified STL:
a centered moving-average trend is iteratively refined, and the seasonal
component is the mean detrended value of each position in the cycle
(cycle-subseries smoothing).
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import pandas as pd

from ..core.config import HISTORY_WEEKS, WEEKLY_PATTERN

DECOMPOSITION_METHOD = (
    "STL-style decomposition (moving-average trend, cycle-subseries seasonality)"
)


def stl_decompose(values, period: int = 7, n_iter: int = 3) -> Dict[str, pd.Series]:
    """Decompose a series into trend, seasonal and residual components."""
    y = pd.Series([float(v) for v in values], dtype=float)
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full cycles are required for decomposition")

    phase = pd.Series([i % period for i in range(n)])
    seasonal = pd.Series(0.0, index=y.index)
    trend = y.copy()
    for _ in range(n_iter):
        deseasonalised = y - seasonal
        trend = (
            deseasonalised.rolling(window=period, center=True, min_periods=1)
            .mean()
            .bfill()
            .ffill()
        )
        detrended = y - trend
        phase_means = detrended.groupby(phase).mean()
        phase_means = phase_means - phase_means.mean()
        seasonal = phase.map(phase_means).astype(float)
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_weekly_profile(base_daily_orders: float) -> Tuple[List[float], str]:
    """Build a 7-day (Monday-first) volume profile whose mean equals 1.0.

    A synthetic multi-week history is generated around the base volume using the
    weekly pattern, decomposed with STL, and the seasonal component is converted
    to multiplicative day-of-week factors.
    """
    if base_daily_orders is None or not math.isfinite(base_daily_orders) or base_daily_orders <= 0:
        return [1.0] * 7, "none (no order volume)"

    history = pd.Series(
        [
            base_daily_orders * WEEKLY_PATTERN[i % 7] * (1.0 + 0.002 * i / 7.0)
            for i in range(HISTORY_WEEKS * 7)
        ],
        dtype=float,
    )
    parts = stl_decompose(history, period=7)
    level = float(history.mean())
    raw = [1.0 + float(parts["seasonal"].iloc[k]) / level for k in range(7)]
    raw = [max(value, 0.01) for value in raw]
    mean_value = sum(raw) / 7.0
    profile = [value / mean_value for value in raw]
    return profile, DECOMPOSITION_METHOD
