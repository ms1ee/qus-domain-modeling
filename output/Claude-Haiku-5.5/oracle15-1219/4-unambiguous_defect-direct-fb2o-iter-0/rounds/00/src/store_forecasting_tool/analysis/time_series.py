"""Simplified STL decomposition and weekly order fluctuation curves (standard library only)."""

from __future__ import annotations

import random
from typing import Dict, List, Sequence

from ..core.benchmarks import HOLIDAY_UPLIFT

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SYNTHETIC_WEEKS = 8
SYNTHETIC_NOISE = 0.03
RANDOM_SEED = 42


def moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average with shrinking windows at the edges."""
    n = len(values)
    if window <= 1 or n == 0:
        return [float(v) for v in values]
    half = window // 2
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def stl_decompose(series: Sequence[float], period: int, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components (STL-style).

    Iterates: cycle-subseries smoothing for the seasonal component, then a
    low-pass filter (period-length moving average followed by a 3-point
    moving average) to extract the trend.
    """
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    values = [float(v) for v in series]
    trend = [0.0] * n
    seasonal = [0.0] * n

    for _ in range(inner_iterations):
        detrended = [values[i] - trend[i] for i in range(n)]
        cycle = [0.0] * n
        for phase in range(period):
            idx = list(range(phase, n, period))
            smooth = moving_average([detrended[i] for i in idx], 3)
            for i, v in zip(idx, smooth):
                cycle[i] = v
        mean_seasonal = sum(cycle[:period]) / period
        seasonal = [c - mean_seasonal for c in cycle]
        deseasonalised = [values[i] - seasonal[i] for i in range(n)]
        trend = moving_average(moving_average(deseasonalised, period), 3)

    remainder = [values[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def weekly_profile(decomposition: Dict[str, List[float]], period: int = 7) -> List[float]:
    """Convert the seasonal component into a multiplicative weekly profile with mean 1."""
    trend = decomposition["trend"]
    seasonal = decomposition["seasonal"]
    level = sum(trend) / len(trend) if trend else 1.0
    if abs(level) < 1e-9:
        level = 1.0
    raw: List[float] = []
    for phase in range(period):
        vals = [seasonal[i] for i in range(phase, len(seasonal), period)]
        factor = (level + sum(vals) / len(vals)) / level
        raw.append(max(0.0, factor))
    mean_factor = sum(raw) / period
    if mean_factor <= 0:
        return [1.0] * period
    return [r / mean_factor for r in raw]


def weekly_fluctuation_curves(
    base_daily: float,
    pattern: Sequence[float],
    weeks: int = SYNTHETIC_WEEKS,
    seed: int = RANDOM_SEED,
) -> Dict[str, object]:
    """Generate order volume fluctuation curves for weekdays, weekends and holidays.

    A reference demand history is built from the business-type weekly pattern
    with deterministic noise, decomposed with STL, and the seasonal component
    is converted into per-weekday multipliers.
    """
    period = len(pattern)
    rng = random.Random(seed)
    history = [
        float(pattern[i % period]) * (1.0 + rng.gauss(0.0, SYNTHETIC_NOISE))
        for i in range(period * weeks)
    ]
    decomposition = stl_decompose(history, period)
    profile = weekly_profile(decomposition, period)

    weekly_volumes = {name: float(base_daily) * p for name, p in zip(WEEKDAY_NAMES, profile)}
    weekday_values = [weekly_volumes[n] for n in WEEKDAY_NAMES[:5]]
    weekend_values = [weekly_volumes[n] for n in WEEKDAY_NAMES[5:]]

    return {
        "weekly_profile": {name: float(p) for name, p in zip(WEEKDAY_NAMES, profile)},
        "weekly_order_volumes": weekly_volumes,
        "weekday": sum(weekday_values) / len(weekday_values),
        "weekend": sum(weekend_values) / len(weekend_values),
        "holiday": float(base_daily) * HOLIDAY_UPLIFT,
    }
