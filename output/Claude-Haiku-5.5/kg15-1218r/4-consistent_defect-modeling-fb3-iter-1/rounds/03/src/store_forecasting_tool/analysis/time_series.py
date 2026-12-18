"""STL-style seasonal-trend decomposition implemented with the standard library.

The decomposition follows the STL idea: an iterative loop that alternates
between estimating the seasonal component (cycle-subseries means) and the
trend component (moving average of the de-seasonalised series), leaving a
residual component.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence


def _weights(period: int) -> List[float]:
    if period % 2 == 1:
        return [1.0] * period
    # Even period: 2 x period moving average with half weights at the ends.
    return [0.5] + [1.0] * (period - 1) + [0.5]


def _moving_average(values: Sequence[float], period: int) -> List[float]:
    n = len(values)
    weights = _weights(period)
    total = sum(weights)
    if n < len(weights):
        mean = sum(values) / n if n else 0.0
        return [mean] * n

    half = len(weights) // 2
    out: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        acc = 0.0
        for j, w in enumerate(weights):
            acc += w * values[i - half + j]
        out[i] = acc / total

    first = next(i for i, v in enumerate(out) if v is not None)
    last = max(i for i, v in enumerate(out) if v is not None)
    for i in range(first):
        out[i] = out[first]
    for i in range(last + 1, n):
        out[i] = out[last]
    return [float(v) for v in out]  # type: ignore[arg-type]


def _seasonal_component(values: Sequence[float], period: int) -> List[float]:
    sums = [0.0] * period
    counts = [0] * period
    for i, v in enumerate(values):
        sums[i % period] += v
        counts[i % period] += 1
    means = [sums[p] / counts[p] if counts[p] else 0.0 for p in range(period)]
    centre = sum(means) / period
    means = [m - centre for m in means]
    return [means[i % period] for i in range(len(values))]


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Args:
        values: the observed series.
        period: seasonal period length (7 for weekly seasonality).
        iterations: number of inner trend/seasonal refinement loops.

    Returns:
        dict with keys "trend", "seasonal" and "residual" (lists of floats).
    """
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    trend = _moving_average(y, period)
    seasonal = [0.0] * n
    for _ in range(max(1, iterations)):
        detrended = [y[i] - trend[i] for i in range(n)]
        seasonal = _seasonal_component(detrended, period)
        deseasonalised = [y[i] - seasonal[i] for i in range(n)]
        trend = _moving_average(deseasonalised, period)

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {
        "trend": [round(v, 4) for v in trend],
        "seasonal": [round(v, 4) for v in seasonal],
        "residual": [round(v, 4) for v in residual],
    }
