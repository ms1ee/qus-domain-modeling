"""STL-style seasonal-trend decomposition implemented with the standard library."""
from __future__ import annotations

from typing import Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> list[float]:
    if window % 2 == 0:
        window += 1
    half = window // 2
    n = len(values)
    result: list[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    series: Sequence[float],
    period: int = 7,
    n_iter: int = 3,
    trend_window: int | None = None,
) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Uses the iterative STL scheme (inner loop): the trend is a centered moving
    average of the de-seasonalized series, the seasonal component is the
    mean-centered cycle-subseries average of the detrended series.
    Returns {"trend": [...], "seasonal": [...], "residual": [...]}.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    values = [float(v) for v in series]
    n = len(values)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    window = trend_window or period
    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(max(1, n_iter)):
        deseasoned = [v - s for v, s in zip(values, seasonal)]
        trend = _centered_moving_average(deseasoned, window)
        detrended = [v - t for v, t in zip(values, trend)]
        cycle: list[float] = []
        for k in range(period):
            points = detrended[k::period]
            cycle.append(sum(points) / len(points))
        center = sum(cycle) / period
        cycle = [c - center for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]

    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
