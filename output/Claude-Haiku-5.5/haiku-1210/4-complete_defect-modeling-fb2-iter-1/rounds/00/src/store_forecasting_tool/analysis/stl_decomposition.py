"""Lightweight STL-style seasonal-trend decomposition implemented in pure Python.

The decomposition follows the STL idea: an iterative split of a series into a
trend component (centred moving averages of one period, smoothed twice) and a
seasonal component (cycle-subseries means of the detrended series). It avoids
external dependencies such as statsmodels.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average; edges use the available neighbours."""
    if window < 1:
        raise ValueError("window must be at least 1")
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    values: Sequence[float], period: int = 7, iterations: int = 3
) -> Dict[str, List[float]]:
    """Decompose ``values`` into trend, seasonal and residual components (additive)."""
    if period < 2:
        raise ValueError("period must be at least 2")
    series = [float(v) for v in values]
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    trend = centered_moving_average(series, period)
    seasonal = [0.0] * n
    for _ in range(max(1, iterations)):
        detrended = [v - t for v, t in zip(series, trend)]
        cycle_means = []
        for position in range(period):
            subseries = detrended[position::period]
            cycle_means.append(sum(subseries) / len(subseries))
        centre = sum(cycle_means) / period
        cycle_means = [m - centre for m in cycle_means]
        seasonal = [cycle_means[i % period] for i in range(n)]
        deseasonalised = [v - s for v, s in zip(series, seasonal)]
        smoothed = centered_moving_average(deseasonalised, period)
        trend = centered_moving_average(smoothed, period)

    residual = [v - t - s for v, t, s in zip(series, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def seasonal_profile(values: Sequence[float], trend: Sequence[float], period: int = 7) -> List[float]:
    """Multiplicative day-of-period index (mean 1.0) estimated from value/trend ratios."""
    sums = [0.0] * period
    counts = [0] * period
    for i, (value, level) in enumerate(zip(values, trend)):
        ratio = value / level if level > 0 else 1.0
        sums[i % period] += ratio
        counts[i % period] += 1
    profile = [s / c if c else 1.0 for s, c in zip(sums, counts)]
    mean = sum(profile) / period
    if mean <= 0:
        return [1.0] * period
    return [p / mean for p in profile]
