"""Seasonal-trend decomposition (STL-style) implemented in pure Python.

This is a simplified STL: the trend is extracted with a centred moving
average of one seasonal cycle, the seasonal component is the cycle-phase
mean of the detrended series, and the two steps are iterated.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Returns a dict with keys "trend", "seasonal" and "residual", each a list
    of the same length as ``values``. Requires at least two full periods.
    """
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2.")
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required for decomposition.")

    trend_window = period if period % 2 == 1 else period + 1
    seasonal = [0.0] * n
    trend = [0.0] * n

    for _ in range(max(1, iterations)):
        deseasonalised = [y[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, trend_window)
        detrended = [y[i] - trend[i] for i in range(n)]
        phase_means: List[float] = []
        for phase in range(period):
            values_in_phase = detrended[phase::period]
            phase_means.append(sum(values_in_phase) / len(values_in_phase))
        centre = sum(phase_means) / period
        phase_means = [m - centre for m in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
