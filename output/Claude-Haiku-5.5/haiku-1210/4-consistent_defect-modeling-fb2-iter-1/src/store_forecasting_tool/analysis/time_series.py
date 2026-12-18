"""Simplified STL (Seasonal-Trend decomposition) for weekly demand patterns.

The decomposition iteratively estimates a moving-average trend and a
period-wise seasonal component (cycle-subseries means), which mirrors the
structure of STL without requiring external statistical packages.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average; edges use the available neighbours."""
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 5) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    series = [float(v) for v in values]
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    trend = [0.0] * n
    cycle = [0.0] * period
    for _ in range(iterations):
        detrended = [v - t for v, t in zip(series, trend)]
        cycle = [sum(detrended[p::period]) / len(detrended[p::period]) for p in range(period)]
        centre = sum(cycle) / period
        cycle = [c - centre for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]
        deseasonalised = [v - s for v, s in zip(series, seasonal)]
        trend = centered_moving_average(deseasonalised, period)

    seasonal = [cycle[i % period] for i in range(n)]
    residual = [v - t - s for v, t, s in zip(series, trend, seasonal)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_cycle": cycle,
    }


def build_weekly_series(
    profile: Sequence[float],
    weeks: int = 4,
    base_level: float = 100.0,
    growth_per_day: float = 0.002,
) -> List[float]:
    """Synthetic daily demand series starting on a Monday, using a weekly profile."""
    if len(profile) != 7:
        raise ValueError("weekly profile must contain exactly 7 values (Monday first)")
    return [
        base_level * (1.0 + growth_per_day * i) * profile[i % 7]
        for i in range(weeks * 7)
    ]


def daily_volume_factors(profile: Sequence[float], weeks: int = 4) -> List[float]:
    """Normalised day-of-week volume factors (Monday first, mean = 1) from STL."""
    values = build_weekly_series(profile, weeks=weeks)
    decomposition = stl_decompose(values, period=7)
    level = sum(values) / len(values)
    factors = [(level + c) / level for c in decomposition["seasonal_cycle"]]
    mean_factor = sum(factors) / len(factors)
    return [f / mean_factor for f in factors]
