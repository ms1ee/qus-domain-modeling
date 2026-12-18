"""Pure-Python STL (Seasonal-Trend decomposition using Loess).

A simplified but faithful implementation of Cleveland et al. (1990): an inner loop
alternating cycle-subseries smoothing, low-pass filtering and trend smoothing.
Only the standard library is used.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence


@dataclass(frozen=True)
class STLResult:
    """Components of an STL decomposition."""

    observed: list[float]
    trend: list[float]
    seasonal: list[float]
    residual: list[float]


def _odd(value: int) -> int:
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _tricube(u: float) -> float:
    a = abs(u)
    if a >= 1.0:
        return 0.0
    return (1.0 - a ** 3) ** 3


def loess_at(xs: Sequence[float], ys: Sequence[float], x0: float, window: int) -> float:
    """Local linear (tricube-weighted) regression evaluated at ``x0``."""
    n = len(xs)
    if n == 0:
        return 0.0
    window = max(1, min(int(window), n))
    nearest = sorted(range(n), key=lambda i: abs(xs[i] - x0))[:window]
    bandwidth = max(abs(xs[i] - x0) for i in nearest)
    if bandwidth <= 0:
        bandwidth = 1.0
    points = []
    for i in nearest:
        weight = _tricube((xs[i] - x0) / bandwidth)
        if weight > 0:
            points.append((xs[i], ys[i], weight))
    if not points:
        return ys[nearest[0]]
    total_weight = sum(w for _, _, w in points)
    mean_x = sum(x * w for x, _, w in points) / total_weight
    mean_y = sum(y * w for _, y, w in points) / total_weight
    sxx = sum(w * (x - mean_x) ** 2 for x, _, w in points)
    if sxx < 1e-12:
        return mean_y
    sxy = sum(w * (x - mean_x) * (y - mean_y) for x, y, w in points)
    slope = sxy / sxx
    return mean_y + slope * (x0 - mean_x)


def _loess_series(values: Sequence[float], window: int) -> list[float]:
    xs = [float(i) for i in range(len(values))]
    return [loess_at(xs, values, x, window) for x in xs]


def _moving_average(values: Sequence[float], window: int) -> list[float]:
    """Centred moving average; the window is truncated at both ends."""
    n = len(values)
    half = window // 2
    result: list[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    series: Sequence[float],
    period: int,
    seasonal_window: int = 7,
    trend_window: Optional[int] = None,
    low_pass_window: Optional[int] = None,
    inner_iterations: int = 2,
) -> STLResult:
    """Decompose ``series`` into trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    y = [float(v) for v in series]
    n = len(y)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    s_win = _odd(max(3, seasonal_window))
    if trend_window is None:
        trend_window = math.ceil(1.5 * period / (1.0 - 1.5 / s_win))
    t_win = _odd(max(3, trend_window))
    l_win = _odd(max(3, low_pass_window if low_pass_window else period))

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        detrended = [y[i] - trend[i] for i in range(n)]

        # Step 1: cycle-subseries smoothing
        cycle = [0.0] * n
        for phase in range(period):
            indices = list(range(phase, n, period))
            subseries = [detrended[i] for i in indices]
            smoothed = _loess_series(subseries, min(s_win, len(subseries)))
            for j, i in enumerate(indices):
                cycle[i] = smoothed[j]

        # Step 2: low-pass filter of the cycle-subseries
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        low = _loess_series(low, min(l_win, n))

        # Step 3: seasonal component and deseasonalised series
        seasonal = [cycle[i] - low[i] for i in range(n)]
        deseasonalised = [y[i] - seasonal[i] for i in range(n)]

        # Step 4: trend smoothing
        trend = _loess_series(deseasonalised, min(t_win, n))

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return STLResult(observed=y, trend=trend, seasonal=seasonal, residual=residual)
