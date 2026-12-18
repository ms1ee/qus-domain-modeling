"""Simplified STL (Seasonal-Trend decomposition) implemented with pandas only."""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence, Set
from datetime import date

import pandas as pd


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    Uses an iterative STL-style procedure: cycle-subseries smoothing for the seasonal
    component and a centred moving average of one period for the trend.
    """
    y = pd.Series([float(v) for v in values], dtype=float)
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")
    phases = pd.Series([i % period for i in range(n)], dtype=int)
    trend = pd.Series(float(y.mean()), index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(iterations):
        detrended = y - trend
        cycle = pd.Series(0.0, index=y.index)
        for phase in range(period):
            mask = phases == phase
            smoothed = detrended[mask].rolling(window=3, center=True, min_periods=1).mean()
            cycle.loc[mask] = smoothed.tolist()
        seasonal = cycle - cycle.mean()
        deseasoned = y - seasonal
        trend = deseasoned.rolling(window=period, center=True, min_periods=1).mean()
    residual = y - trend - seasonal
    return pd.DataFrame({
        "observed": y,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    })


def day_type_multipliers(dates: Sequence[date], values: Sequence[float],
                         holidays: Iterable[date] | Set[date], period: int = 7) -> Dict[str, float]:
    """Extract weekday / weekend / holiday multipliers from an STL decomposition.

    Each multiplier is the average ratio of observed volume to trend for that day type,
    normalised so that the average weekly volume equals 1.0.
    """
    neutral = {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0}
    if len(values) < 2 * period:
        return neutral
    holiday_set = set(holidays)
    decomposed = stl_decompose(values, period=period)
    buckets: Dict[str, List[float]] = {"weekday": [], "weekend": [], "holiday": []}
    for day, observed, trend in zip(dates, values, decomposed["trend"].tolist()):
        if trend <= 0:
            continue
        ratio = float(observed) / trend
        if day in holiday_set:
            buckets["holiday"].append(ratio)
        elif day.weekday() >= 5:
            buckets["weekend"].append(ratio)
        else:
            buckets["weekday"].append(ratio)
    raw = {key: (sum(items) / len(items) if items else 1.0) for key, items in buckets.items()}
    weekly_mean = (5 * raw["weekday"] + 2 * raw["weekend"]) / 7.0
    if weekly_mean <= 0:
        return neutral
    return {key: value / weekly_mean for key, value in raw.items()}
