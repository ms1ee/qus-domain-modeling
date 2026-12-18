"""A compact, dependency-free STL-style seasonal-trend decomposition.

The decomposition iterates between a trend estimate (double moving average over
one seasonal period) and a seasonal estimate (cycle-subseries means, centred so
that the seasonal component sums to zero over one period).
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    if window <= 1:
        return [float(v) for v in values]
    half = window // 2
    n = len(values)
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def stl_decompose(series: Sequence[float], period: int = 7, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose ``series`` into trend, seasonal and residual components.

    Returns a dict with keys ``"trend"``, ``"seasonal"`` and ``"residual"``.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    values = [float(v) for v in series]
    n = len(values)
    if n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    seasonal = [0.0] * n
    trend = [sum(values) / n] * n
    for _ in range(max(1, inner_iterations)):
        deseasonalised = [v - s for v, s in zip(values, seasonal)]
        trend = _centered_moving_average(
            _centered_moving_average(deseasonalised, period), 3
        )
        detrended = [v - t for v, t in zip(values, trend)]
        phase_means: List[float] = []
        for phase in range(period):
            cycle = detrended[phase::period]
            phase_means.append(sum(cycle) / len(cycle))
        grand_mean = sum(phase_means) / period
        seasonal = [phase_means[i % period] - grand_mean for i in range(n)]

    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
