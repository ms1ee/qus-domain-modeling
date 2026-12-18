"""Simplified STL-style seasonal-trend decomposition implemented in pure Python."""

from __future__ import annotations

from statistics import mean


def _moving_average(values: list[float], window: int) -> list[float]:
    """Centered moving average; edges are filled with the nearest valid value."""
    n = len(values)
    half = window // 2
    smoothed: list[float | None] = [None] * n
    for i in range(half, n - half):
        smoothed[i] = mean(values[i - half : i + half + 1])
    first = smoothed[half]
    last = smoothed[n - half - 1]
    for i in range(half):
        smoothed[i] = first
    for i in range(n - half, n):
        smoothed[i] = last
    return [float(v) for v in smoothed]  # type: ignore[arg-type]


def stl_decompose(values: list[float], period: int = 7, iterations: int = 3) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    The seasonal cycle is returned for one period, where index 0 corresponds to
    the first observation. The seasonal component is centered (mean zero).

    Args:
        values: observed series.
        period: seasonal period (odd, >= 3). Weekly data uses 7.
        iterations: number of backfitting iterations.

    Returns:
        dict with keys "trend", "seasonal" (length == period) and "remainder".
    """
    if period < 3 or period % 2 == 0:
        raise ValueError("period must be an odd integer >= 3")
    data = [float(v) for v in values]
    n = len(data)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    seasonal_cycle = [0.0] * period
    trend = [mean(data)] * n
    for _ in range(iterations):
        seasonal_full = [seasonal_cycle[i % period] for i in range(n)]
        deseasonalized = [v - s for v, s in zip(data, seasonal_full)]
        trend = _moving_average(deseasonalized, period)
        detrended = [v - t for v, t in zip(data, trend)]
        cycle = [mean(detrended[k::period]) for k in range(period)]
        offset = mean(cycle)
        seasonal_cycle = [c - offset for c in cycle]

    remainder = [
        v - t - seasonal_cycle[i % period]
        for i, (v, t) in enumerate(zip(data, trend))
    ]
    return {"trend": trend, "seasonal": seasonal_cycle, "remainder": remainder}
