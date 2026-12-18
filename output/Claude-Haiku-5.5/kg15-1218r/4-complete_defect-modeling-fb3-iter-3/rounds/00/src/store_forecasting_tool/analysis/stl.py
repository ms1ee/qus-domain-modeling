"""STL-style additive seasonal-trend decomposition implemented in pure Python.

The decomposition iteratively estimates a centred moving-average trend and
a seasonal component averaged by phase, following the STL inner loop.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    prefix = [0.0]
    for value in values:
        prefix.append(prefix[-1] + value)
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        result.append((prefix[hi] - prefix[lo]) / (hi - lo))
    return result


def decompose_stl(values: Sequence[float], period: int, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    y = [float(v) for v in values]
    n = len(y)
    if n < 2 * period:
        raise ValueError(f"at least {2 * period} observations are required")

    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        deseasonalised = [y[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, period)
        trend = _centered_moving_average(trend, period)
        detrended = [y[i] - trend[i] for i in range(n)]

        phase_sum = [0.0] * period
        phase_count = [0] * period
        for i, value in enumerate(detrended):
            phase_sum[i % period] += value
            phase_count[i % period] += 1
        phase_mean = [phase_sum[p] / phase_count[p] for p in range(period)]
        centre = sum(phase_mean) / period
        phase_mean = [p - centre for p in phase_mean]
        seasonal = [phase_mean[i % period] for i in range(n)]

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
