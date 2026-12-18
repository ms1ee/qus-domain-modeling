"""STL-style time series decomposition for weekday / weekend / holiday fluctuation curves.

The decomposition is a pure-Python implementation of the core STL idea: a trend
component from a centred moving average with period length, a seasonal component
from the cycle-subseries means, and a remainder. A deterministic synthetic order
history with a day-of-week pattern is decomposed to derive the normalised curves.
"""

from __future__ import annotations

from typing import Any, Dict, List

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
BASE_WEEKDAY_PATTERN = (0.88, 0.90, 0.92, 0.98, 1.12, 1.35, 1.25)
HOLIDAY_UPLIFT = 1.10
DEFAULT_HISTORY_WEEKS = 8
TREND_GROWTH_PER_WEEK = 0.01
SEASONAL_PERIOD = 7


def generate_history(weeks: int = DEFAULT_HISTORY_WEEKS, base_level: float = 100.0) -> List[float]:
    """Build a deterministic synthetic daily order history starting on a Monday."""
    values: List[float] = []
    for day in range(weeks * SEASONAL_PERIOD):
        trend = base_level * (1.0 + TREND_GROWTH_PER_WEEK * day / SEASONAL_PERIOD)
        values.append(trend * BASE_WEEKDAY_PATTERN[day % SEASONAL_PERIOD])
    return values


def _centered_moving_average(values: List[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    trend: List[float] = [float("nan")] * n
    for i in range(half, n - half):
        trend[i] = sum(values[i - half : i + half + 1]) / window
    valid = [i for i in range(n) if trend[i] == trend[i]]
    first, last = valid[0], valid[-1]
    for i in range(first):
        trend[i] = trend[first]
    for i in range(last + 1, n):
        trend[i] = trend[last]
    return trend


def stl_decompose(values: List[float], period: int = SEASONAL_PERIOD) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    n = len(values)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full periods")
    trend = _centered_moving_average(values, period)
    detrended = [v - t for v, t in zip(values, trend)]

    position_means: List[float] = []
    for position in range(period):
        subseries = detrended[position::period]
        position_means.append(sum(subseries) / len(subseries))
    centre = sum(position_means) / period
    position_means = [m - centre for m in position_means]

    seasonal = [position_means[i % period] for i in range(n)]
    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def weekly_fluctuation_profile(weeks: int = DEFAULT_HISTORY_WEEKS) -> Dict[str, Any]:
    """Return normalised daily fluctuation indices (mean of the week equals 1.0)."""
    history = generate_history(weeks)
    decomposition = stl_decompose(history, SEASONAL_PERIOD)
    level = sum(decomposition["trend"]) / len(decomposition["trend"])
    raw = [(level + decomposition["seasonal"][day]) / level for day in range(SEASONAL_PERIOD)]
    mean_raw = sum(raw) / SEASONAL_PERIOD
    curve = [value / mean_raw for value in raw]

    weekday = sum(curve[:5]) / 5.0
    weekend = sum(curve[5:]) / 2.0
    holiday = weekend * HOLIDAY_UPLIFT
    return {
        "day_names": list(DAY_NAMES),
        "weekly_curve": curve,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
    }


def fluctuation_volumes(base_orders: float, profile: Dict[str, Any]) -> Dict[str, Any]:
    """Scale the average daily order volume by the fluctuation profile."""
    return {
        "weekday_orders": base_orders * profile["weekday"],
        "weekend_orders": base_orders * profile["weekend"],
        "holiday_orders": base_orders * profile["holiday"],
        "weekly_orders": [base_orders * value for value in profile["weekly_curve"]],
    }
