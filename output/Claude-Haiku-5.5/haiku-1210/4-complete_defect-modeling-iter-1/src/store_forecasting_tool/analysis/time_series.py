"""Time series utilities: synthetic daily series and STL-style decomposition.

The decomposition is an additive STL-style procedure implemented with pandas
only: a centered moving-average trend, an iteratively refined weekly seasonal
component, and a residual. The fluctuation curves are derived from it for
weekdays, weekends and holidays.
"""

from __future__ import annotations

import random
from typing import Any

import pandas as pd

DECOMPOSITION_METHOD = "STL-style additive decomposition (pandas)"
WEEKLY_PATTERN = (0.94, 0.92, 0.93, 0.97, 1.08, 1.24, 1.18)  # Mon..Sun
HOLIDAY_UPLIFT = 1.30
DEFAULT_SERIES_DAYS = 84
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def generate_synthetic_daily_series(base_orders: float,
                                    days: int = DEFAULT_SERIES_DAYS,
                                    seed: int = 2024,
                                    start: str = "2024-01-01") -> pd.Series:
    """Build a deterministic daily order series with a weekly pattern and noise."""
    rng = random.Random(seed)
    mean_pattern = sum(WEEKLY_PATTERN) / len(WEEKLY_PATTERN)
    profile = [v / mean_pattern for v in WEEKLY_PATTERN]
    index = pd.date_range(start, periods=days, freq="D")
    values = []
    for stamp in index:
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(float(base_orders) * profile[stamp.dayofweek] * noise)
    return pd.Series(values, index=index, name="orders")


def decompose_stl_like(series: pd.Series, period: int = 7, iterations: int = 2) -> dict[str, Any]:
    """Decompose a daily series into trend, weekly seasonal and residual parts."""
    dow = series.index.dayofweek
    seasonal = pd.Series(0.0, index=series.index)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    profile = pd.Series(dtype=float)
    for _ in range(max(1, iterations)):
        deseasonalized = series - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        profile = detrended.groupby(dow).mean()
        profile = profile - profile.mean()
        seasonal = pd.Series([float(profile.get(int(d), 0.0)) for d in dow], index=series.index)
    residual = series - trend - seasonal
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_profile": profile,
    }


def build_fluctuation_curves(decomposition: dict[str, Any]) -> dict[str, Any]:
    """Derive weekday, weekend and holiday order volume curves."""
    level = float(decomposition["trend"].mean())
    profile = decomposition["seasonal_profile"]
    effects = [float(profile.get(i, 0.0)) for i in range(7)]
    weekday_effect = sum(effects[0:5]) / 5.0
    weekend_effect = sum(effects[5:7]) / 2.0
    weekday = max(0.0, level + weekday_effect)
    weekend = max(0.0, level + weekend_effect)
    holiday = weekend * HOLIDAY_UPLIFT
    daily_profile = {
        WEEKDAY_NAMES[i]: round(max(0.0, level + effects[i]), 2) for i in range(7)
    }
    return {
        "decomposition_method": DECOMPOSITION_METHOD,
        "weekday": round(weekday, 2),
        "weekend": round(weekend, 2),
        "holiday": round(holiday, 2),
        "daily_profile": daily_profile,
    }
