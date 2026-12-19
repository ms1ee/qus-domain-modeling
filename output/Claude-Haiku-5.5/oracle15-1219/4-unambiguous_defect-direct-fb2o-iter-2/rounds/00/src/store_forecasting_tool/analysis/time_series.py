"""A lightweight STL-style (seasonal-trend decomposition) implementation.

Only pandas is used; the decomposition uses an iterative moving-average trend
and cycle-subseries seasonal means (multiplicative form).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import pandas as pd

WEEK_PERIOD = 7
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_SYNTHETIC_WEEK_PATTERN = (0.88, 0.90, 0.92, 0.95, 1.10, 1.28, 1.22)


def build_synthetic_history(base_level: float, weeks: int = 8) -> List[float]:
    """Build a deterministic daily order history starting on a Monday.

    The history follows a typical chain-restaurant weekly profile with a mild
    deterministic fluctuation, which the decomposition then recovers.
    """
    values: List[float] = []
    for i in range(weeks * WEEK_PERIOD):
        wiggle = 1.0 + 0.03 * math.sin(i * 0.9)
        values.append(base_level * _SYNTHETIC_WEEK_PATTERN[i % WEEK_PERIOD] * wiggle)
    return values


def stl_decompose(values: Sequence[float], period: int = WEEK_PERIOD, iterations: int = 3) -> Dict[str, object]:
    """Decompose a series into trend, seasonal, and residual components (multiplicative)."""
    if len(values) < 2 * period:
        raise ValueError("At least two full seasonal periods are required for decomposition.")

    series = pd.Series([float(v) for v in values], dtype=float)
    positions = [i % period for i in range(len(series))]
    seasonal = pd.Series([1.0] * len(series), dtype=float)
    trend = series.copy()
    factors: List[float] = [1.0] * period

    for _ in range(iterations):
        deseasonalised = series / seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        ratio = (series / trend).tolist()

        sums = [0.0] * period
        counts = [0] * period
        for pos, value in zip(positions, ratio):
            if value == value:  # skip NaN
                sums[pos] += value
                counts[pos] += 1
        means = [s / c if c else 1.0 for s, c in zip(sums, counts)]
        average = sum(means) / period
        factors = [m / average for m in means]
        seasonal = pd.Series([factors[p] for p in positions], dtype=float)

    residual = series / (trend * seasonal)
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
        "factors": factors,
    }


def weekly_seasonal_factors(history: Optional[Sequence[float]] = None) -> List[float]:
    """Return seven day-of-week factors (Mon..Sun) with mean 1.0.

    If no observed history is supplied, a calibrated synthetic history is used.
    """
    data = list(history) if history is not None else build_synthetic_history(100.0, weeks=8)
    return list(stl_decompose(data)["factors"])
