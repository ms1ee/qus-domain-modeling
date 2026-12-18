"""Seasonal-trend decomposition (STL-style) implemented in pure Python.

The decomposition follows the inner loop of the STL algorithm:
cycle-subseries smoothing for the seasonal component and a moving-average
filter for the trend component. It is used to derive order volume
fluctuation curves for weekdays, weekends and holidays.
"""
from __future__ import annotations

from typing import Dict, List, Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centered moving average with truncated windows at the boundaries."""
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        low = max(0, i - half)
        high = min(n, i + half + 1)
        segment = values[low:high]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    values: Sequence[float],
    period: int,
    iterations: int = 3,
    trend_window: int | None = None,
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Args:
        values: the observed series.
        period: the seasonal period (e.g. 7 for weekly seasonality).
        iterations: number of inner-loop iterations.
        trend_window: optional moving-average window for the trend.

    Returns:
        dict with keys ``trend``, ``seasonal`` and ``residual``.
    """
    series = [float(v) for v in values]
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods of data are required")

    window = trend_window or (period if period % 2 == 1 else period + 1)
    trend = [0.0] * n
    seasonal = [0.0] * n

    for _ in range(max(1, iterations)):
        detrended = [series[i] - trend[i] for i in range(n)]

        # Cycle-subseries smoothing: average each seasonal position.
        cycle = [0.0] * n
        for offset in range(period):
            positions = range(offset, n, period)
            mean_value = sum(detrended[i] for i in positions) / len(positions)
            for i in positions:
                cycle[i] = mean_value

        # Remove the level of the seasonal component so it sums to zero per cycle.
        level = sum(cycle[:period]) / period
        seasonal = [c - level for c in cycle]

        deseasonalized = [series[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalized, window)

    residual = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
