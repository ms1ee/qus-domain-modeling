"""STL-style time series decomposition for order volume fluctuation curves.

The decomposition uses a centred moving average for the trend (window = one
weekly period) and period-averaged detrended values for the seasonal component,
which is the core idea of STL with a 7-day seasonal period.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd

PERIOD = 7
WEEKS = 4
WEEKDAY_PATTERN: List[float] = [0.90, 0.90, 0.92, 0.95, 1.10, 1.25, 1.15]  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.30


def build_daily_series(base_orders: float, weeks: int = WEEKS) -> List[float]:
    """Synthesise a daily order series from the base volume and the weekly pattern."""
    days = weeks * PERIOD
    return [base_orders * WEEKDAY_PATTERN[d % PERIOD] for d in range(days)]


def stl_decompose(series: Sequence[float], period: int = PERIOD) -> Dict[str, object]:
    """Decompose a series into trend, seasonal and residual components."""
    values = [float(v) for v in series]
    n = len(values)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    s = pd.Series(values, dtype=float)
    trend = s.rolling(window=period, center=True).mean()
    detrended = s - trend

    positions = [i % period for i in range(n)]
    group_keys = pd.Series(positions, index=s.index)
    seasonal_mean = detrended.groupby(group_keys).mean()
    seasonal_mean = seasonal_mean.reindex(range(period)).fillna(0.0)
    seasonal_mean = seasonal_mean - seasonal_mean.mean()
    seasonal_profile = [float(seasonal_mean.iloc[p]) for p in range(period)]
    seasonal = [seasonal_profile[p] for p in positions]

    trend_filled = trend.bfill().ffill()
    residual = s - trend_filled - pd.Series(seasonal, index=s.index, dtype=float)
    return {
        "trend": trend_filled.tolist(),
        "seasonal": seasonal,
        "seasonal_profile": seasonal_profile,
        "residual": residual.tolist(),
    }


def fluctuation_curves(base_orders: float) -> Dict[str, object]:
    """Generate weekday/weekend/holiday order volume curves.

    Returns:
        weekly_profile: 7 multipliers (Mon..Sun) averaging to 1.0.
        daily_orders_by_weekday: expected orders for Mon..Sun.
        period_orders: average daily orders for "weekday", "weekend" and "holiday".
    """
    base = float(base_orders)
    if base <= 0:
        profile = [1.0] * PERIOD
    else:
        series = build_daily_series(base)
        decomposed = stl_decompose(series)
        level = sum(series) / len(series)
        profile = [(level + s) / level for s in decomposed["seasonal_profile"]]

    daily = [base * p for p in profile]
    weekday = sum(daily[:5]) / 5
    weekend = sum(daily[5:]) / 2
    return {
        "weekly_profile": profile,
        "daily_orders_by_weekday": daily,
        "period_orders": {
            "weekday": weekday,
            "weekend": weekend,
            "holiday": base * HOLIDAY_MULTIPLIER,
        },
    }
