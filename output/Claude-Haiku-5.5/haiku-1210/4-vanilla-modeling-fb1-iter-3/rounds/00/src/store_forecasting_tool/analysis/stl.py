"""Simplified seasonal-trend decomposition (STL-style) using only pandas.

The trend is a centred moving average over one period, the seasonal component
is the robust (median) cycle-subseries average, and the residual is what remains.
"""
from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd


def decompose_series(values: Sequence[float], period: int = 7) -> Dict[str, object]:
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods are required")

    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend

    profile: List[float] = []
    for i in range(period):
        profile.append(float(detrended.iloc[i::period].median()))
    centre = sum(profile) / period
    profile = [p - centre for p in profile]

    seasonal = pd.Series([profile[i % period] for i in range(n)], dtype=float)
    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
        "seasonal_profile": profile,
    }
