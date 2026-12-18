"""Pure-Python STL-style seasonal-trend decomposition (loess-free simplified STL).

The decomposition alternates between a centred moving-average trend and
per-position seasonal means (inner loop of STL), returning trend, seasonal and
remainder components.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    if n < window:
        raise ValueError("series is shorter than the smoothing window")
    half = window // 2
    raw: List[float] = [float("nan")] * n
    for i in range(half, n - half):
        raw[i] = sum(values[i - half : i + half + 1]) / window
    valid = [i for i, v in enumerate(raw) if not (v != v)]
    first, last = valid[0], valid[-1]
    for i in range(first):
        raw[i] = raw[first]
    for i in range(last + 1, n):
        raw[i] = raw[last]
    return raw


def stl_decompose(values: Sequence[float], period: int = 7, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    Args:
        values: observed series.
        period: seasonal period (must be an odd integer >= 3).
        inner_iterations: number of inner-loop passes.

    Returns:
        dict with keys "trend", "seasonal", "remainder" and "cycle" (one seasonal value per position).
    """
    if period < 3 or period % 2 == 0:
        raise ValueError("period must be an odd integer >= 3")
    series = [float(v) for v in values]
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    seasonal = [0.0] * n
    trend = [0.0] * n
    cycle: List[float] = [0.0] * period
    for _ in range(max(1, inner_iterations)):
        deseasoned = [series[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasoned, period)
        detrended = [series[i] - trend[i] for i in range(n)]
        cycle = []
        for k in range(period):
            subset = detrended[k::period]
            cycle.append(sum(subset) / len(subset))
        mean_cycle = sum(cycle) / period
        cycle = [c - mean_cycle for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]

    remainder = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder, "cycle": cycle}
