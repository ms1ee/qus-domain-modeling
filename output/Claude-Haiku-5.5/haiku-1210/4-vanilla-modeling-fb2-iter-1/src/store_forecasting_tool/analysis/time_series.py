"""STL-style time series decomposition and order fluctuation curves."""

from __future__ import annotations

from statistics import mean
from typing import Dict, Iterable, List, Optional

SEASON_LENGTH = 7
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DAY_OF_WEEK_FACTORS = (0.85, 0.85, 0.90, 0.95, 1.10, 1.25, 1.15)
HOLIDAY_UPLIFT = 1.35
HISTORY_WEEKS = 8
HOLIDAY_POSITIONS = (21, 22, 23)  # day positions inside each 28-day block
HOLIDAY_BLOCK_DAYS = 28
DECOMPOSITION_METHOD = "STL (seasonal-trend decomposition with moving-average trend)"


def centered_moving_average(values: List[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    result = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        result.append(sum(values[lo:hi]) / (hi - lo))
    return result


def stl_decompose(values: Iterable[float], period: int = SEASON_LENGTH, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Additive STL-style decomposition.

    Returns trend (length n), seasonal (length period, centred cycle) and residual (length n).
    """
    series = [float(v) for v in values]
    n = len(series)
    if period < 2 or n < 2 * period:
        raise ValueError("Need at least two full seasonal periods to decompose a series")
    seasonal_full = [0.0] * n
    trend = [0.0] * n
    cycle: List[float] = [0.0] * period
    for _ in range(inner_iterations):
        deseasoned = [v - s for v, s in zip(series, seasonal_full)]
        trend = centered_moving_average(deseasoned, period)
        detrended = [v - t for v, t in zip(series, trend)]
        cycle = []
        for position in range(period):
            sub = detrended[position::period]
            cycle.append(sum(sub) / len(sub))
        centre = sum(cycle) / period
        cycle = [c - centre for c in cycle]
        seasonal_full = [cycle[i % period] for i in range(n)]
    residual = [v - t - s for v, t, s in zip(series, trend, seasonal_full)]
    return {"trend": trend, "seasonal": cycle, "residual": residual}


def build_fluctuation_curves(
    base_daily_orders: float,
    weeks: int = HISTORY_WEEKS,
    holiday_days: Optional[Iterable[int]] = None,
) -> Dict[str, object]:
    """Build weekday / weekend / holiday order curves around the base daily order volume.

    A synthetic history is generated from the base volume (weekday pattern, slow growth,
    holiday uplift), decomposed with STL, and the seasonal and holiday components are
    converted into per-period curves.
    """
    base = max(0.0, float(base_daily_orders))
    total_days = weeks * SEASON_LENGTH
    if holiday_days is None:
        holiday_set = {d for d in range(total_days) if d % HOLIDAY_BLOCK_DAYS in HOLIDAY_POSITIONS}
    else:
        holiday_set = {int(d) for d in holiday_days if 0 <= int(d) < total_days}

    history = []
    for day in range(total_days):
        growth = 1.0 + 0.002 * day
        factor = DAY_OF_WEEK_FACTORS[day % SEASON_LENGTH]
        if day in holiday_set:
            factor *= HOLIDAY_UPLIFT
        history.append(base * growth * factor)

    decomposition = stl_decompose(history)
    level = mean(history)
    if level > 0:
        relative = [s / level for s in decomposition["seasonal"]]
        holiday_residuals = [decomposition["residual"][d] for d in sorted(holiday_set)]
        holiday_relative = mean(holiday_residuals) / level if holiday_residuals else 0.0
    else:
        relative = [0.0] * SEASON_LENGTH
        holiday_relative = 0.0

    weekday_points = [
        {"label": DAY_LABELS[i], "orders": round(max(0.0, base * (1.0 + relative[i])), 2)}
        for i in range(5)
    ]
    weekend_points = [
        {"label": DAY_LABELS[i], "orders": round(max(0.0, base * (1.0 + relative[i])), 2)}
        for i in (5, 6)
    ]
    holiday_value = max(0.0, base * (1.0 + holiday_relative))
    return {
        "baseDailyOrders": round(base, 2),
        "weekday": {"decompositionMethod": DECOMPOSITION_METHOD, "points": weekday_points},
        "weekend": {"decompositionMethod": DECOMPOSITION_METHOD, "points": weekend_points},
        "holiday": {
            "decompositionMethod": DECOMPOSITION_METHOD,
            "points": [{"label": "Holiday", "orders": round(holiday_value, 2)}],
        },
    }
