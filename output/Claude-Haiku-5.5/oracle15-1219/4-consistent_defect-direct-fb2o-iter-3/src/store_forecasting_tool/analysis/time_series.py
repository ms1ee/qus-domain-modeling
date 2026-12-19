"""STL-style seasonal decomposition used for period order fluctuation curves.

The decomposition follows the STL structure: trend (centred moving average over
one seasonal cycle), seasonal component (mean detrended value per position in
the cycle, centred to zero mean) and remainder.
"""
from __future__ import annotations

import pandas as pd

from ..core.constants import (
    DAY_PATTERN,
    FORECAST_WEEKS,
    HOLIDAY_DAY_INDEXES,
    HOLIDAY_MULTIPLIER,
    WEEKLY_PERIOD,
)

_PATTERN_MEAN = sum(DAY_PATTERN) / len(DAY_PATTERN)


def stl_decompose(values, period: int = WEEKLY_PERIOD) -> dict:
    """Decompose a series into trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    if len(series) < 2 * period:
        raise ValueError("At least two full seasonal cycles are required")

    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend
    positions = [i % period for i in range(len(series))]
    cycle_means = detrended.groupby(positions).mean()
    cycle_means = cycle_means - cycle_means.mean()
    cycle = [float(cycle_means.loc[p]) for p in range(period)]
    seasonal = pd.Series([cycle[p] for p in positions], dtype=float)
    residual = series - trend - seasonal

    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
        "cycle": cycle,
    }


def _mean(values: list[float], fallback: float) -> float:
    return float(sum(values) / len(values)) if values else float(fallback)


def build_period_order_curves(
    base_orders: float,
    weeks: int = FORECAST_WEEKS,
    holiday_multiplier: float = HOLIDAY_MULTIPLIER,
) -> dict:
    """Generate daily order fluctuation curves for weekdays, weekends and holidays.

    base_orders is the average daily order volume. The observed daily curve is
    base * day-of-week factor (normalised to mean 1), with holiday uplift applied
    to HOLIDAY_DAY_INDEXES. STL decomposition then yields the adjusted curve
    (trend + seasonal) used for weekday and weekend averages.
    """
    total_days = weeks * WEEKLY_PERIOD
    observed = []
    for idx in range(total_days):
        factor = DAY_PATTERN[idx % WEEKLY_PERIOD] / _PATTERN_MEAN
        if idx in HOLIDAY_DAY_INDEXES:
            factor *= holiday_multiplier
        observed.append(float(base_orders) * factor)

    parts = stl_decompose(observed, WEEKLY_PERIOD)
    adjusted = [t + s for t, s in zip(parts["trend"], parts["seasonal"])]

    weekday_values: list[float] = []
    weekend_values: list[float] = []
    holiday_values: list[float] = []
    for idx, value in enumerate(observed):
        if idx in HOLIDAY_DAY_INDEXES:
            holiday_values.append(value)
        elif idx % WEEKLY_PERIOD in (5, 6):
            weekend_values.append(adjusted[idx])
        else:
            weekday_values.append(adjusted[idx])

    return {
        "daily_curve": observed,
        "weekday_avg": _mean(weekday_values, base_orders),
        "weekend_avg": _mean(weekend_values, base_orders),
        "holiday_avg": _mean(holiday_values, base_orders),
        "weekly_seasonal_profile": parts["cycle"],
    }
