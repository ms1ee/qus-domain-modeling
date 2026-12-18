"""Pure-Python moving averages and a simplified STL (Seasonal-Trend decomposition using Loess) routine."""

from __future__ import annotations


def moving_average(values: list[float], window: int) -> list[float]:
    """Centered moving average with shrinking windows at the edges. Window should be odd."""
    if window < 1:
        raise ValueError("window must be >= 1")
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
    values: list[float],
    period: int = 7,
    inner_iterations: int = 2,
    trend_window: int | None = None,
) -> tuple[list[float], list[float], list[float]]:
    """Decompose a series into (trend, seasonal, residual) components.

    Implements the inner loop of STL: cycle-subseries smoothing, low-pass filtering to remove
    level leakage from the seasonal component, and loess-like trend smoothing.
    """
    n = len(values)
    if period < 2:
        raise ValueError("period must be >= 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")
    if trend_window is None:
        trend_window = 2 * period + 1
    if trend_window % 2 == 0:
        trend_window += 1

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        detrended = [values[i] - trend[i] for i in range(n)]
        cycle = [0.0] * n
        for k in range(period):
            subseries = detrended[k::period]
            smoothed = moving_average(subseries, 3)
            for j, value in enumerate(smoothed):
                cycle[k + j * period] = value
        low = moving_average(cycle, period)
        low = moving_average(low, period)
        low = moving_average(low, 3)
        seasonal = [cycle[i] - low[i] for i in range(n)]
        deseasonalized = [values[i] - seasonal[i] for i in range(n)]
        trend = moving_average(deseasonalized, trend_window)

    residual = [values[i] - trend[i] - seasonal[i] for i in range(n)]
    return trend, seasonal, residual
