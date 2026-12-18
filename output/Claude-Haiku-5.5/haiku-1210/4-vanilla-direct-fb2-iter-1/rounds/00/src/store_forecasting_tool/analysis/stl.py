"""Pure-Python STL-style seasonal-trend decomposition (no external statistics package)."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple


def _ensure_odd(value: int) -> int:
    value = max(3, int(value))
    return value if value % 2 == 1 else value + 1


def moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centered moving average with shrinking windows at the edges."""
    n = len(values)
    if n == 0:
        return []
    window = max(1, min(int(window), n))
    half = window // 2
    output: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        output.append(sum(values[lo:hi]) / (hi - lo))
    return output


def stl_decompose(
    series: Sequence[float],
    period: int,
    seasonal_window: int = 7,
    trend_window: Optional[int] = None,
    inner_iterations: int = 2,
) -> Tuple[List[float], List[float], List[float]]:
    """Decompose a series into (trend, seasonal, residual) using an STL-style procedure.

    The inner loop alternates between cycle-subseries smoothing (seasonal),
    low-pass removal, and moving-average trend extraction.
    """
    y = [float(v) for v in series]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    seasonal_window = _ensure_odd(seasonal_window)
    if trend_window is None:
        trend_window = _ensure_odd(math.ceil(1.5 * period / (1 - 1.5 / seasonal_window)))
    else:
        trend_window = _ensure_odd(trend_window)

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        detrended = [y[i] - trend[i] for i in range(n)]
        cycle = [0.0] * n
        for phase in range(period):
            indices = list(range(phase, n, period))
            smoothed = moving_average([detrended[i] for i in indices], seasonal_window)
            for j, idx in enumerate(indices):
                cycle[idx] = smoothed[j]
        low = moving_average(moving_average(moving_average(cycle, period), period), 3)
        seasonal = [cycle[i] - low[i] for i in range(n)]
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = moving_average(deseasonalized, trend_window)

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return trend, seasonal, residual
