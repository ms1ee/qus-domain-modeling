"""STL-style time series decomposition producing order fluctuation curves.

The decomposition follows the Seasonal-Trend decomposition by Loess (STL) idea:
an iterative inner loop estimates the seasonal component by cycle-subseries
averages and the trend by moving-average smoothing. Pure standard library is used
so that no statsmodels dependency is required.
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Dict, List, Sequence, Tuple

PERIOD = 7
WEEKDAY_PROFILE: Tuple[float, ...] = (0.90, 0.92, 0.95, 0.98, 1.08, 1.22, 1.15)  # Mon..Sun
HOLIDAY_FACTOR = 1.35
# (start month, start day), (end month, end day) - fixed public holiday windows.
HOLIDAY_RANGES = (
    ((1, 1), (1, 3)),
    ((4, 4), (4, 6)),
    ((5, 1), (5, 5)),
    ((10, 1), (10, 7)),
    ((12, 25), (12, 25)),
)
SERIES_START = date(2024, 1, 1)  # a Monday, so index % 7 == weekday
SERIES_WEEKS = 52
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def is_holiday(day: date) -> bool:
    """Return True if the date falls inside one of the configured holiday windows."""
    for (sm, sd), (em, ed) in HOLIDAY_RANGES:
        if date(day.year, sm, sd) <= day <= date(day.year, em, ed):
            return True
    return False


def moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average; edges use the available (shrinking) window."""
    half = window // 2
    n = len(values)
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: Sequence[float], period: int = PERIOD,
                  inner_iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components (additive)."""
    n = len(values)
    if n < 2 * period:
        raise ValueError("Series is too short for the requested period.")
    trend = moving_average(values, period)
    seasonal = [0.0] * n
    for _ in range(inner_iterations):
        detrended = [values[i] - trend[i] for i in range(n)]
        cycle: List[float] = []
        for k in range(period):
            segment = detrended[k::period]
            cycle.append(sum(segment) / len(segment))
        centre = sum(cycle) / period
        cycle = [c - centre for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]
        deseasonalised = [values[i] - seasonal[i] for i in range(n)]
        trend = moving_average(moving_average(deseasonalised, period), 3)
    residual = [values[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def synthetic_daily_series(seed: int = 2024):
    """Build a deterministic one-year daily profile (unit base) with weekday and holiday effects."""
    rng = random.Random(seed)
    days = [SERIES_START + timedelta(days=i) for i in range(SERIES_WEEKS * 7)]
    values: List[float] = []
    for day in days:
        factor = WEEKDAY_PROFILE[day.weekday()]
        if is_holiday(day):
            factor *= HOLIDAY_FACTOR
        noise = 1.0 + rng.uniform(-0.02, 0.02)
        values.append(factor * noise)
    return days, values


def _variance(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values) / len(values)


def fluctuation_curves(base_orders: float) -> Dict[str, object]:
    """Generate order fluctuation curves for weekdays, weekends and holidays.

    The average daily order volume over the year equals ``base_orders``; each
    day-type value is scaled from the STL components of the normalised profile.
    """
    base = float(base_orders)
    days, series = synthetic_daily_series()
    components = stl_decompose(series)
    trend = components["trend"]
    seasonal = components["seasonal"]
    residual = components["residual"]
    norm = sum(series) / len(series)

    smooth = [trend[i] + seasonal[i] for i in range(len(series))]
    groups: Dict[str, List[float]] = {"weekday": [], "weekend": [], "holiday": []}
    per_day: List[List[float]] = [[] for _ in range(7)]
    for i, day in enumerate(days):
        if is_holiday(day):
            groups["holiday"].append(smooth[i] + residual[i])
        else:
            key = "weekend" if day.weekday() >= 5 else "weekday"
            groups[key].append(smooth[i])
            per_day[day.weekday()].append(smooth[i])

    def scaled(vals: List[float]) -> float:
        if not vals:
            return base
        return base * (sum(vals) / len(vals)) / norm

    weekly_curve = [round(scaled(v), 2) if v else round(base, 2) for v in per_day]
    seasonal_var_total = _variance([seasonal[i] + residual[i] for i in range(len(series))])
    strength = 0.0
    if seasonal_var_total > 0:
        strength = max(0.0, 1.0 - _variance(residual) / seasonal_var_total)

    return {
        "weekday": round(scaled(groups["weekday"]), 2),
        "weekend": round(scaled(groups["weekend"]), 2),
        "holiday": round(scaled(groups["holiday"]), 2),
        "weekly_curve": weekly_curve,
        "day_labels": list(DAY_LABELS),
        "seasonal_strength": round(strength, 4),
        "period": PERIOD,
        "method": "STL-style additive decomposition (moving-average inner loop)",
    }
