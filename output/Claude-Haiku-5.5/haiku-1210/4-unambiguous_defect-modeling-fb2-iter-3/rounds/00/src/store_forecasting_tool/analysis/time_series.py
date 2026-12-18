"""STL-style seasonal-trend decomposition and order volume fluctuation curves."""

from __future__ import annotations

import random
from typing import Dict, List

import pandas as pd

PERIOD_TYPES = ("weekday", "weekend", "holiday")
DAY_TYPE_MULTIPLIERS = {"weekday": 1.0, "weekend": 1.18, "holiday": 1.35}
HOLIDAY_DAY_RANGES = ((14, 17), (42, 45), (70, 73))
SEASONAL_PERIOD = 7


def stl_decompose(series: pd.Series, period: int = SEASONAL_PERIOD, iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    Uses an iterative STL-style procedure: a centered moving average for the
    trend, and per-position seasonal means of the detrended series.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    values = series.astype(float)
    n = len(values)
    if n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    positions = pd.Series([i % period for i in range(n)], index=values.index)
    seasonal = pd.Series(0.0, index=values.index)
    trend = pd.Series(0.0, index=values.index)

    for _ in range(max(1, iterations)):
        deseasonal = values - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        detrended = values - trend
        period_means = detrended.groupby(positions).mean()
        period_means = period_means - period_means.mean()
        seasonal = positions.map(period_means).astype(float)

    residual = values - trend - seasonal
    return pd.DataFrame({
        "observed": values,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    })


def _day_type(day_index: int) -> str:
    for start, end in HOLIDAY_DAY_RANGES:
        if start <= day_index < end:
            return "holiday"
    return "weekend" if day_index % 7 in (5, 6) else "weekday"


def build_order_volume_curves(base_daily_orders: float, weeks: int = 12,
                              seed: int = 42) -> Dict[str, Dict[str, float]]:
    """Generate weekday, weekend and holiday order volume curves.

    A reproducible synthetic daily history is generated from the base daily
    order volume, decomposed with STL, and the per-day-type averages are
    rescaled so that the overall average equals the base daily order volume.
    """
    base = max(float(base_daily_orders), 0.0)
    days = weeks * 7
    rng = random.Random(seed)

    day_types: List[str] = [_day_type(day) for day in range(days)]
    raw_values = []
    for day, day_type in enumerate(day_types):
        noise = 1.0 + rng.gauss(0.0, 0.03)
        raw_values.append(max(0.0, DAY_TYPE_MULTIPLIERS[day_type] * (1.0 + 0.001 * day) * noise))

    series = pd.Series(raw_values, index=pd.RangeIndex(days, name="day"))
    decomposition = stl_decompose(series)
    overall_mean = float(decomposition["observed"].mean())
    scale = base / overall_mean if overall_mean > 0 else 0.0
    type_index = pd.Series(day_types, index=decomposition.index)

    curves: Dict[str, Dict[str, float]] = {}
    for period_type in PERIOD_TYPES:
        subset = decomposition[type_index == period_type]
        curves[period_type] = {
            "period_type": period_type,
            "daily_order_volume": float(subset["observed"].mean() * scale),
            "trend_component": float(subset["trend"].mean() * scale),
            "seasonal_component": float(subset["seasonal"].mean() * scale),
            "residual_component": float(subset["residual"].mean() * scale),
        }
    return curves
