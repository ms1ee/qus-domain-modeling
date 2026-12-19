"""Order volume time-series decomposition and fluctuation curves.

statsmodels is not among the allowed dependencies, so this module implements an
STL-style seasonal-trend decomposition (iterative centered moving-average trend
plus a weekly seasonal index) directly with pandas. It decomposes a daily order
history into trend, seasonal (day-of-week) and residual (holiday effect) parts,
and turns the resulting period indices into hourly volume curves for weekdays,
weekends and holidays.
"""

from __future__ import annotations

import random
from datetime import date

import pandas as pd

WEEKDAY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.08, 1.22, 1.18)  # Mon..Sun base shape
HOLIDAY_MULTIPLIER = 1.30
HOLIDAY_DATES = (
    date(2024, 2, 10),
    date(2024, 2, 11),
    date(2024, 2, 12),
    date(2024, 2, 13),
    date(2024, 2, 14),
    date(2024, 2, 15),
    date(2024, 2, 16),
    date(2024, 2, 17),
)
HISTORY_START = date(2024, 1, 1)
HISTORY_WEEKS = 8
PERIOD_NAMES = ("weekday", "weekend", "holiday")
DECOMPOSITION_METHOD = (
    "STL-style seasonal-trend decomposition (centered rolling-mean trend, "
    "weekly period 7, 2 inner iterations, pandas-only implementation)"
)

# Hourly share of daily orders (lunch and dinner peaks); normalized at use time
HOURLY_WEIGHTS = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.1,
    0.3, 0.6, 0.9, 1.0, 1.4, 2.3,
    2.8, 2.0, 1.1, 0.9, 1.0, 1.7,
    2.4, 2.6, 1.8, 1.0, 0.6, 0.2,
)


def build_history(base_level: float, seed: int = 2024) -> pd.Series:
    """Build a synthetic daily order history with weekly pattern, holidays and noise."""
    rng = random.Random(seed)
    holidays = set(HOLIDAY_DATES)
    days = HISTORY_WEEKS * 7
    index = pd.date_range(start=HISTORY_START, periods=days, freq="D")
    values = []
    for position, timestamp in enumerate(index):
        value = base_level * WEEKDAY_PATTERN[timestamp.dayofweek]
        if timestamp.date() in holidays:
            value *= HOLIDAY_MULTIPLIER
        value *= 1.0 + 0.002 * position
        value *= 1.0 + rng.uniform(-0.03, 0.03)
        values.append(value)
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = 7, inner_iterations: int = 2) -> pd.DataFrame:
    """STL-style decomposition into observed, trend, seasonal and residual components."""
    dow = pd.Series(series.index.dayofweek, index=series.index)
    seasonal = pd.Series(1.0, index=series.index)
    trend = series.rolling(period, center=True, min_periods=1).mean()
    for _ in range(inner_iterations):
        deseasonalized = series / seasonal
        trend = deseasonalized.rolling(period, center=True, min_periods=1).mean()
        detrended = series / trend
        profile = detrended.groupby(dow).mean()
        profile = profile / profile.mean()
        seasonal = dow.map(profile).astype(float)
    residual = series / (trend * seasonal)
    return pd.DataFrame(
        {
            "observed": series,
            "trend": trend,
            "seasonal": seasonal,
            "residual": residual,
        }
    )


def build_volume_curves(average_daily_orders: float, seed: int = 2024) -> dict:
    """Generate hourly order volume curves for weekday, weekend and holiday periods.

    Returns a dict with:
      curves: {period: [24 hourly order volumes]} for an average day of that period type
      period_levels: {period: index relative to an average day}
      seasonal_profile: 7 day-of-week seasonal indices (Mon..Sun)
      decomposition_method: description of the algorithm used
    """
    scale = max(float(average_daily_orders), 0.0)
    history = build_history(1.0, seed)
    parts = stl_decompose(history)

    dates = pd.Series(history.index.date, index=history.index)
    holiday_mask = dates.isin(list(HOLIDAY_DATES))
    weekend_mask = pd.Series(history.index.dayofweek >= 5, index=history.index)
    weekend_only = weekend_mask & ~holiday_mask
    weekday_only = ~weekend_mask & ~holiday_mask

    seasonal = parts["seasonal"]
    residual = parts["residual"]
    levels = {
        "weekday": float(seasonal[weekday_only].mean()),
        "weekend": float(seasonal[weekend_only].mean()),
        "holiday": float(residual[holiday_mask].mean()) if holiday_mask.any() else HOLIDAY_MULTIPLIER,
    }

    total_weight = sum(HOURLY_WEIGHTS)
    hourly_profile = [weight / total_weight for weight in HOURLY_WEIGHTS]
    curves = {
        name: [round(scale * level * share, 4) for share in hourly_profile]
        for name, level in levels.items()
    }
    seasonal_profile = [
        round(float(value), 4)
        for value in parts.groupby(history.index.dayofweek)["seasonal"].mean().tolist()
    ]
    return {
        "curves": curves,
        "period_levels": {name: round(level, 4) for name, level in levels.items()},
        "seasonal_profile": seasonal_profile,
        "decomposition_method": DECOMPOSITION_METHOD,
    }
