"""Simplified STL-style seasonal decomposition built on pandas.

The decomposition iterates a centred moving-average trend extraction with
cycle-subseries averaging for the seasonal component, which follows the
structure of the STL algorithm without the LOESS smoothing step.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence

import pandas as pd


@dataclass
class Decomposition:
    trend: List[float]
    seasonal: List[float]
    residual: List[float]


def _centered_moving_average(series: pd.Series, period: int) -> pd.Series:
    rolled = series.rolling(period, center=True, min_periods=period).mean()
    if period % 2 == 0:
        # 2 x MA for even periods so the average is centred on each observation.
        rolled = rolled.rolling(2).mean().shift(-1)
    return rolled.interpolate(limit_direction="both").bfill().ffill()


def stl_decompose(values: Sequence[float], period: int, iterations: int = 3) -> Decomposition:
    """Decompose a series into trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    y = pd.Series([float(v) for v in values], dtype="float64")
    n = len(y)
    if n < 2 * period:
        raise ValueError(f"need at least {2 * period} observations for period {period}")

    seasonal = pd.Series(0.0, index=y.index, dtype="float64")
    trend = y.copy()
    for _ in range(max(1, iterations)):
        trend = _centered_moving_average(y - seasonal, period)
        detrended = y - trend
        profile = [float(detrended.iloc[k::period].mean()) for k in range(period)]
        centre = sum(profile) / period
        profile = [value - centre for value in profile]
        seasonal = pd.Series(
            [profile[i % period] for i in range(n)], index=y.index, dtype="float64"
        )

    residual = y - trend - seasonal
    return Decomposition(
        trend=[float(v) for v in trend],
        seasonal=[float(v) for v in seasonal],
        residual=[float(v) for v in residual],
    )


def average_cycle_profile(values: Sequence[float], period: int) -> List[float]:
    """Average fitted level (trend + seasonal) for each position within the cycle."""
    decomposition = stl_decompose(values, period)
    fitted = [t + s for t, s in zip(decomposition.trend, decomposition.seasonal)]
    sums = [0.0] * period
    counts = [0] * period
    for index, value in enumerate(fitted):
        slot = index % period
        sums[slot] += value
        counts[slot] += 1
    return [sums[slot] / counts[slot] for slot in range(period)]
