"""Simplified STL (Seasonal-Trend decomposition based on Loess) implementation.

This is a dependency-free approximation: the seasonal component is estimated
with robust cycle-subseries averages and the trend with a centred moving
average of one seasonal period. Robustness weights down-weight outliers.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return 0.0
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    count = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(count):
        low = max(0, i - half)
        high = min(count, i + half + 1)
        segment = values[low:high]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    values: Sequence[float],
    period: int = 7,
    inner_iterations: int = 2,
    robust_iterations: int = 1,
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    Returns a dict with keys ``trend``, ``seasonal``, ``remainder`` and ``weights``.
    """
    series = [float(v) for v in values]
    count = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if count < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    weights = [1.0] * count
    trend = [0.0] * count
    seasonal = [0.0] * count
    remainder = [0.0] * count

    for robust_pass in range(robust_iterations + 1):
        for _ in range(inner_iterations):
            detrended = [series[i] - trend[i] for i in range(count)]

            cycle = [0.0] * period
            for phase in range(period):
                indices = range(phase, count, period)
                weight_sum = sum(weights[i] for i in indices)
                if weight_sum > 0:
                    cycle[phase] = sum(weights[i] * detrended[i] for i in indices) / weight_sum
            centre = sum(cycle) / period
            cycle = [value - centre for value in cycle]

            seasonal = [cycle[i % period] for i in range(count)]
            deseasonalised = [series[i] - seasonal[i] for i in range(count)]
            trend = _moving_average(deseasonalised, period)

        remainder = [series[i] - trend[i] - seasonal[i] for i in range(count)]

        if robust_pass < robust_iterations:
            scale = 6.0 * _median([abs(r) for r in remainder])
            if scale <= 0:
                break
            weights = [
                (1.0 - (abs(r) / scale) ** 2) ** 2 if abs(r) < scale else 0.0
                for r in remainder
            ]

    return {
        "trend": trend,
        "seasonal": seasonal,
        "remainder": remainder,
        "weights": weights,
    }
