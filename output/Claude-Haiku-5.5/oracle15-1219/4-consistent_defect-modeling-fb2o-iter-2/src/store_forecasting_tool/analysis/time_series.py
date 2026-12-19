"""Time series decomposition for hourly order volume curves.

Implements an STL-style seasonal-trend decomposition (iterative seasonal
averaging with centred moving-average trend extraction) without external
dependencies. Curves are produced for weekday, weekend and holiday periods.
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence

DECOMPOSITION_METHOD = "STL (seasonal-trend decomposition, simplified)"
HOURS_PER_DAY = 24
HISTORY_DAYS = 14
STL_ITERATIONS = 3
TIME_PERIOD_TYPES = ("weekday", "weekend", "holiday")

HOURLY_BASE_PROFILE = (
    0.20, 0.10, 0.05, 0.03, 0.03, 0.05,   # 00:00 - 05:59
    0.20, 0.40, 0.60, 0.80, 1.60, 2.40,   # 06:00 - 11:59
    2.80, 2.20, 1.20, 0.80, 0.70, 0.90,   # 12:00 - 17:59
    1.80, 2.60, 2.40, 1.80, 1.00, 0.50,   # 18:00 - 23:59
)


def _centered_moving_average(values: Sequence[float], period: int) -> List[float]:
    """Centred moving average with edge clamping (2xMA for even periods)."""
    n = len(values)
    half = period // 2
    if period % 2 == 1:
        weights = [1.0] * period
    else:
        weights = [0.5] + [1.0] * (period - 1) + [0.5]
    output: List[float] = []
    for i in range(n):
        total = 0.0
        for k, weight in enumerate(weights):
            j = min(max(i - half + k, 0), n - 1)
            total += weight * values[j]
        output.append(total / period)
    return output


def stl_decompose(
    series: Sequence[float], period: int, iterations: int = STL_ITERATIONS
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    n = len(series)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [series[i] - trend[i] for i in range(n)]
        phase_means: List[float] = []
        for k in range(period):
            values = detrended[k::period]
            phase_means.append(sum(values) / len(values))
        centre = sum(phase_means) / period
        phase_means = [value - centre for value in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]
        deseasonal = [series[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonal, period)

    residual = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _hour_adjustment(period_type: str, hour: int) -> float:
    """Day-type specific shape adjustments to the base hourly profile."""
    if period_type == "weekend":
        if 10 <= hour <= 14 or 17 <= hour <= 21:
            return 1.2
        return 1.0
    if period_type == "holiday":
        if 11 <= hour <= 13:
            return 1.3
        if 17 <= hour <= 21:
            return 1.35
        if hour >= 22 or hour <= 6:
            return 0.8
        return 1.1
    return 1.0


def _synthetic_history(period_type: str) -> List[float]:
    """Generate a deterministic hourly history with trend and weekly fluctuation."""
    values: List[float] = []
    for index in range(HISTORY_DAYS * HOURS_PER_DAY):
        hour = index % HOURS_PER_DAY
        trend = 1.0 + 0.001 * index
        weekly = 1.0 + 0.03 * math.sin(2.0 * math.pi * index / (HOURS_PER_DAY * 7))
        values.append(
            HOURLY_BASE_PROFILE[hour]
            * _hour_adjustment(period_type, hour)
            * trend
            * weekly
        )
    return values


def build_volume_curves(daily_orders: float) -> Dict[str, List[float]]:
    """Return hourly order volume curves for each time period type.

    Each curve has 24 values (one per hour) that sum to ``daily_orders``.
    """
    curves: Dict[str, List[float]] = {}
    for period_type in TIME_PERIOD_TYPES:
        history = _synthetic_history(period_type)
        decomposition = stl_decompose(history, HOURS_PER_DAY, STL_ITERATIONS)
        seasonal = decomposition["seasonal"][:HOURS_PER_DAY]
        trend = decomposition["trend"]
        level = sum(trend) / len(trend)
        raw = [max(0.0, level + value) for value in seasonal]
        total = sum(raw)
        if total <= 0:
            shares = [1.0 / HOURS_PER_DAY] * HOURS_PER_DAY
        else:
            shares = [value / total for value in raw]
        curves[period_type] = [daily_orders * share for share in shares]
    return curves
