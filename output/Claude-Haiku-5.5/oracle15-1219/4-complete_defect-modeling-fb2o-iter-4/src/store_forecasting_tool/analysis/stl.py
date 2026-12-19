"""Seasonal-trend decomposition (STL-style) implemented with the standard library.

The decomposition follows the STL idea: an iterative loop that alternates
between estimating a trend (moving average over one seasonal period) and
estimating a seasonal component (cycle-subseries means), then removes the
seasonal part from the residual series.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average; edges are filled with the nearest valid value."""
    n = len(values)
    half = window // 2
    raw: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        segment = values[i - half:i + half + 1]
        raw[i] = sum(segment) / len(segment)
    first = next(v for v in raw if v is not None)
    last = next(v for v in reversed(raw) if v is not None)
    result: List[float] = []
    for i, value in enumerate(raw):
        if value is None:
            value = first if i < half else last
        result.append(value)
    return result


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, object]:
    """Decompose a series into trend, seasonal and residual components.

    Returns a dict with keys "trend", "seasonal", "residual" (lists of the same
    length as values) and "seasonal_pattern" (one centred value per phase).
    """
    if period < 3 or period % 2 == 0:
        raise ValueError("period must be an odd integer >= 3")
    data = [float(v) for v in values]
    n = len(data)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    seasonal = [0.0] * n
    trend = [0.0] * n
    phase_means = [0.0] * period
    for _ in range(max(1, iterations)):
        deseasonalised = [d - s for d, s in zip(data, seasonal)]
        trend = _moving_average(deseasonalised, period)
        detrended = [d - t for d, t in zip(data, trend)]
        phase_means = []
        for phase in range(period):
            subseries = detrended[phase::period]
            phase_means.append(sum(subseries) / len(subseries))
        centre = sum(phase_means) / period
        phase_means = [m - centre for m in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]

    residual = [d - t - s for d, t, s in zip(data, trend, seasonal)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_pattern": phase_means,
    }
