"""STL-style time series decomposition and day-type fluctuation curves.

The decomposition is a pure-Python implementation of the classic STL idea
(trend extraction with a centred moving average, seasonal component averaged
per position in the period, remainder as residual). It works on a weekly
period of 7 days, with day 0 being a Monday.
"""

from __future__ import annotations

import random
import statistics
from typing import Dict, List, Optional, Sequence

DEFAULT_WEEKDAY_PROFILE = (0.85, 0.85, 0.90, 0.95, 1.15, 1.30, 1.20)  # Mon..Sun
DEFAULT_HOLIDAY_MULTIPLIER = 1.35
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    trend: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        segment = values[i - half:i + half + 1]
        trend[i] = sum(segment) / window
    defined = [i for i, t in enumerate(trend) if t is not None]
    if not defined:
        raise ValueError("Series is too short for the requested moving-average window")
    first, last = defined[0], defined[-1]
    for i in range(first):
        trend[i] = trend[first]
    for i in range(last + 1, n):
        trend[i] = trend[last]
    return [float(t) for t in trend]  # type: ignore[arg-type]


def decompose_stl_like(values: Sequence[float], period: int = 7) -> Dict[str, object]:
    """Decompose a series into trend, seasonal and residual components."""
    n = len(values)
    if n < 2 * period:
        raise ValueError("At least two full periods are required for decomposition")
    series = [float(v) for v in values]
    trend = _centered_moving_average(series, period)
    detrended = [series[i] - trend[i] for i in range(n)]

    seasonal_raw = []
    for position in range(period):
        items = [detrended[i] for i in range(position, n, period)]
        seasonal_raw.append(sum(items) / len(items))
    mean_seasonal = sum(seasonal_raw) / period
    seasonal_pattern = [s - mean_seasonal for s in seasonal_raw]

    seasonal = [seasonal_pattern[i % period] for i in range(n)]
    residual = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_pattern": seasonal_pattern,
    }


def simulate_weekly_history(
    base_daily_orders: float,
    weeks: int = 8,
    seed: int = 2024,
    profile: Sequence[float] = DEFAULT_WEEKDAY_PROFILE,
) -> List[float]:
    """Generate a deterministic synthetic daily order history around the base level."""
    rng = random.Random(seed)
    mean_profile = sum(profile) / len(profile)
    history: List[float] = []
    for day in range(weeks * 7):
        factor = profile[day % 7] / mean_profile
        noise = 1.0 + rng.gauss(0.0, 0.03)
        history.append(max(base_daily_orders * factor * noise, 0.0))
    return history


def fluctuation_curves(
    base_daily_orders: float,
    holiday_multiplier: float = DEFAULT_HOLIDAY_MULTIPLIER,
    weeks: int = 8,
    seed: int = 2024,
    profile: Sequence[float] = DEFAULT_WEEKDAY_PROFILE,
) -> Dict[str, object]:
    """Build average daily order levels for weekdays, weekends and holidays.

    The weekly history is decomposed with the STL-style routine; the seasonal
    pattern gives the day-of-week fluctuation, which is then averaged by day type.
    """
    history = simulate_weekly_history(base_daily_orders, weeks=weeks, seed=seed, profile=profile)
    decomposition = decompose_stl_like(history, period=7)
    level = sum(history) / len(history)
    pattern = decomposition["seasonal_pattern"]  # type: ignore[index]
    by_weekday = [max(level + pattern[d], 0.0) for d in range(7)]  # type: ignore[index]

    weekday_avg = sum(by_weekday[:5]) / 5
    weekend_avg = sum(by_weekday[5:]) / 2
    holiday_avg = max(base_daily_orders, 0.0) * holiday_multiplier
    residual = decomposition["residual"]  # type: ignore[index]
    residual_std = statistics.pstdev(residual) if len(residual) > 1 else 0.0

    return {
        "weekday": weekday_avg,
        "weekend": weekend_avg,
        "holiday": holiday_avg,
        "by_weekday": {name: value for name, value in zip(WEEKDAY_NAMES, by_weekday)},
        "level": level,
        "residual_std": residual_std,
    }
