"""A lightweight, dependency-free STL-style seasonal-trend decomposition.

The algorithm alternates between a robust (weighted) moving-average trend estimate and
cycle-subseries means for the seasonal component, with bisquare robustness weights
down-weighting outliers (holidays, spikes).
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median


@dataclass
class STLResult:
    trend: list[float]
    seasonal: list[float]
    residual: list[float]


def _weighted_centered_mean(series: list[float], weights: list[float], half: int) -> list[float]:
    n = len(series)
    out = [0.0] * n
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        total_w = 0.0
        total = 0.0
        for j in range(lo, hi):
            total_w += weights[j]
            total += weights[j] * series[j]
        out[i] = total / total_w if total_w > 1e-12 else series[i]
    return out


def _cycle_means(detrended: list[float], weights: list[float], period: int) -> list[float]:
    n = len(detrended)
    means: list[float] = []
    for k in range(period):
        idx = range(k, n, period)
        total_w = sum(weights[j] for j in idx)
        if total_w > 1e-12:
            mean_value = sum(weights[j] * detrended[j] for j in idx) / total_w
        else:
            mean_value = sum(detrended[j] for j in idx) / len(idx)
        means.append(mean_value)
    center = sum(means) / period
    return [m - center for m in means]


def _robust_weights(residual: list[float]) -> list[float]:
    n = len(residual)
    scale = 6.0 * median(abs(r) for r in residual)
    if scale <= 1e-12:
        return [1.0] * n
    weights: list[float] = []
    for r in residual:
        u = abs(r) / scale
        weights.append((1.0 - u * u) ** 2 if u < 1.0 else 0.0)
    return weights


def stl_decompose(
    values: list[float],
    period: int = 7,
    inner_iterations: int = 2,
    robust_iterations: int = 2,
) -> STLResult:
    """Decompose ``values`` into trend, seasonal and residual components."""
    n = len(values)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series is too short for the given period")

    vals = [float(v) for v in values]
    weights = [1.0] * n
    seasonal = [0.0] * n
    trend = [0.0] * n
    half = period // 2

    for _ in range(robust_iterations + 1):
        for _ in range(inner_iterations):
            deseasoned = [v - s for v, s in zip(vals, seasonal)]
            trend = _weighted_centered_mean(deseasoned, weights, half)
            detrended = [v - t for v, t in zip(vals, trend)]
            cycle = _cycle_means(detrended, weights, period)
            seasonal = [cycle[i % period] for i in range(n)]
        resid = [v - t - s for v, t, s in zip(vals, trend, seasonal)]
        weights = _robust_weights(resid)

    residual = [v - t - s for v, t, s in zip(vals, trend, seasonal)]
    return STLResult(trend=trend, seasonal=seasonal, residual=residual)
