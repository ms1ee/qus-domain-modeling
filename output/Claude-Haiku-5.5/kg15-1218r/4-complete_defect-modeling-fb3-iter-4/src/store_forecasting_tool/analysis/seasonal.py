"""STL-style seasonal decomposition implemented with the standard library.

The decomposition follows the STL idea: an iterative loop that estimates the
trend with a centered moving average and the seasonal component as the
period-wise mean of the detrended series, then reports the remainder.
"""

from __future__ import annotations

from typing import Sequence


def centered_moving_average(values: Sequence[float], window: int) -> list[float]:
    """Centered moving average with shrinking windows at the series edges."""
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
    values: Sequence[float], period: int, inner_iterations: int = 3
) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and remainder components (additive).

    Args:
        values: observed series.
        period: seasonal period length (e.g. 7 for weekly seasonality).
        inner_iterations: number of trend/seasonal refinement passes.

    Returns:
        dict with keys "trend", "seasonal", "remainder", each of the same length as values.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    y = [float(v) for v in values]
    n = len(y)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    window = period if period % 2 == 1 else period + 1
    seasonal = [0.0] * n
    trend = [0.0] * n

    for _ in range(max(1, inner_iterations)):
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = centered_moving_average(deseasonalized, window)
        detrended = [y[i] - trend[i] for i in range(n)]

        sums = [0.0] * period
        counts = [0] * period
        for i, value in enumerate(detrended):
            sums[i % period] += value
            counts[i % period] += 1
        cycle = [sums[k] / counts[k] for k in range(period)]
        center = sum(cycle) / period
        cycle = [c - center for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]

    remainder = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def weekly_seasonal_indices(values: Sequence[float], period: int = 7) -> list[float]:
    """Return normalized multiplicative seasonal indices (mean 1.0) for each position.

    Index k corresponds to position k within the period (the series is assumed
    to start at position 0, e.g. Monday for weekly data).
    """
    result = stl_decompose(values, period)
    trend = result["trend"]
    trend_mean = sum(trend) / len(trend) if trend else 0.0
    if trend_mean <= 0:
        return [1.0] * period
    raw = [1.0 + result["seasonal"][k] / trend_mean for k in range(period)]
    mean_raw = sum(raw) / period
    if mean_raw <= 0:
        return [1.0] * period
    return [r / mean_raw for r in raw]
