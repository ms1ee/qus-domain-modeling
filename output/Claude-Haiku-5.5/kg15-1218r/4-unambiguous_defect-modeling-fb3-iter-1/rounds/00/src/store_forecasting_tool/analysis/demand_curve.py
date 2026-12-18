"""Order volume fluctuation curves via an STL-style time series decomposition.

statsmodels is not available, so this module implements a lightweight STL-like
decomposition: a centered moving-average trend, a periodic seasonal component
estimated from detrended values, and the remainder as residual.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import pandas as pd

WEEKDAY_FACTORS: Tuple[float, ...] = (0.92, 0.90, 0.93, 0.95, 1.08, 1.25, 1.18)  # Mon..Sun
HOLIDAY_FACTOR = 1.35
HOLIDAY_CYCLE_DAYS = 56
HOLIDAY_LENGTH_DAYS = 3
HISTORY_WEEKS = 8
SEASON_PERIOD = 7


def stl_decompose(series, period: int = SEASON_PERIOD) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Decompose a series into (trend, seasonal, residual) components.

    Trend: centered moving average over one period.
    Seasonal: mean detrended value per position in the cycle, centered to zero.
    Residual: what remains after removing trend and seasonal parts.
    """
    values = pd.Series(list(series), dtype=float).reset_index(drop=True)
    if len(values) < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values - trend
    positions = pd.Series([i % period for i in range(len(values))])
    seasonal_by_position = detrended.groupby(positions).mean()
    seasonal_by_position = seasonal_by_position - seasonal_by_position.mean()
    seasonal = positions.map(seasonal_by_position).astype(float)
    residual = values - trend - seasonal
    return trend, seasonal, residual


def _mean(values: List[float], default: float) -> float:
    return sum(values) / len(values) if values else default


def build_fluctuation_curves(
    base_daily_orders: float,
    weeks: int = HISTORY_WEEKS,
) -> Dict[str, List[float]]:
    """Build order volume fluctuation curves for weekday, weekend and holiday.

    A deterministic demand history is generated from the base daily orders
    (weekday pattern, holiday spikes, mild growth and a wave), decomposed with
    ``stl_decompose``, and the fluctuation index of each day (actual / trend)
    is averaged per period type and scaled so that the average day equals the
    base daily orders.

    Returns a dict with keys "weekday" (Mon..Fri), "weekend" (Sat, Sun) and
    "holiday" (first, second, third holiday day), each a list of daily orders.
    """
    base = max(float(base_daily_orders), 0.0)
    total_days = weeks * 7

    history: List[float] = []
    for day in range(total_days):
        factor = WEEKDAY_FACTORS[day % 7]
        if _is_holiday(day):
            factor *= HOLIDAY_FACTOR
        growth = 1.0 + 0.002 * day
        wave = 1.0 + 0.02 * math.sin(2.0 * math.pi * day / 28.0)
        history.append(base * factor * growth * wave)

    series = pd.Series(history, dtype=float)
    trend, _seasonal, _residual = stl_decompose(series, SEASON_PERIOD)
    ratio = (series / trend).replace([float("inf"), float("-inf")], float("nan")).fillna(1.0)

    overall = float(ratio.mean()) or 1.0
    scale = base / overall

    weekday_buckets: List[List[float]] = [[] for _ in range(5)]
    weekend_buckets: List[List[float]] = [[] for _ in range(2)]
    holiday_buckets: List[List[float]] = [[] for _ in range(HOLIDAY_LENGTH_DAYS)]
    for day in range(total_days):
        value = float(ratio.iloc[day])
        if _is_holiday(day):
            holiday_buckets[day % HOLIDAY_CYCLE_DAYS].append(value)
        elif day % 7 < 5:
            weekday_buckets[day % 7].append(value)
        else:
            weekend_buckets[day % 7 - 5].append(value)

    return {
        "weekday": [round(_mean(bucket, 1.0) * scale, 2) for bucket in weekday_buckets],
        "weekend": [round(_mean(bucket, 1.0) * scale, 2) for bucket in weekend_buckets],
        "holiday": [round(_mean(bucket, 1.0) * scale, 2) for bucket in holiday_buckets],
    }


def _is_holiday(day: int) -> bool:
    return (day % HOLIDAY_CYCLE_DAYS) < HOLIDAY_LENGTH_DAYS
