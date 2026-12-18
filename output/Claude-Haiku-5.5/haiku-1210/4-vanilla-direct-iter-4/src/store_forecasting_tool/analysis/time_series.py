"""STL-style additive time series decomposition for weekly order fluctuation curves.

The decomposition follows the STL idea (trend + seasonal + residual) using a
centered moving average for the trend and a period-averaged seasonal component.
Only the Python standard library is used.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PERIOD = 7

# Relative daily demand pattern used to build the synthetic weekly history.
DEMAND_PATTERN = (0.92, 0.90, 0.93, 0.98, 1.12, 1.30, 1.25)
HOLIDAY_UPLIFT = 1.15


def build_synthetic_history(weeks: int = 8, pattern: Sequence[float] = DEMAND_PATTERN) -> List[float]:
    """Build a multi-week daily demand history with weekly seasonality."""
    if len(pattern) != PERIOD:
        raise ValueError("pattern must contain exactly 7 values")
    return [float(pattern[i % PERIOD]) for i in range(weeks * PERIOD)]


def centered_moving_average(values: Sequence[float], window: int) -> List[Optional[float]]:
    """Centered moving average; edges without a full window are None."""
    if window % 2 == 0:
        raise ValueError("window must be odd")
    n = len(values)
    half = window // 2
    result: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        segment = values[i - half: i + half + 1]
        result[i] = sum(segment) / window
    return result


def stl_decompose(values: Sequence[float], period: int = PERIOD) -> Dict[str, List[Optional[float]]]:
    """Decompose a series into trend, seasonal and residual components (additive)."""
    if period % 2 == 0:
        raise ValueError("period must be odd")
    n = len(values)
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    trend = centered_moving_average(values, period)

    buckets: List[List[float]] = [[] for _ in range(period)]
    for i in range(n):
        if trend[i] is not None:
            buckets[i % period].append(values[i] - trend[i])

    raw_seasonal = [sum(b) / len(b) if b else 0.0 for b in buckets]
    center = sum(raw_seasonal) / period
    seasonal_pattern = [s - center for s in raw_seasonal]

    seasonal: List[Optional[float]] = [seasonal_pattern[i % period] for i in range(n)]
    residual: List[Optional[float]] = [
        None if trend[i] is None else values[i] - trend[i] - seasonal[i]
        for i in range(n)
    ]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_pattern": seasonal_pattern,
    }


def weekly_profile_factors(values: Sequence[float]) -> List[float]:
    """Multiplicative weekday factors (Mon..Sun) with an average of 1.0."""
    level = sum(values) / len(values)
    if level <= 0:
        raise ValueError("series level must be positive")
    decomposition = stl_decompose(values, PERIOD)
    return [1.0 + s / level for s in decomposition["seasonal_pattern"]]


def build_period_curves(base_daily_orders: float) -> Dict[str, object]:
    """Build order volume fluctuation curves for weekdays, weekends and holidays."""
    history = build_synthetic_history()
    factors = weekly_profile_factors(history)
    weekday_factor = sum(factors[:5]) / 5
    weekend_factor = sum(factors[5:]) / 2
    holiday_factor = weekend_factor * HOLIDAY_UPLIFT
    return {
        "weekly_profile": {name: factor for name, factor in zip(WEEKDAY_NAMES, factors)},
        "period_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_factor,
        },
        "period_daily_orders": {
            "weekday": base_daily_orders * weekday_factor,
            "weekend": base_daily_orders * weekend_factor,
            "holiday": base_daily_orders * holiday_factor,
        },
    }
