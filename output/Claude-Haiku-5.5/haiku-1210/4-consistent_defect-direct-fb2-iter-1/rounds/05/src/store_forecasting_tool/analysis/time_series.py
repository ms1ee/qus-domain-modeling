"""Time series helpers: synthetic weekly order series and an STL-style decomposition.

The decomposition follows the STL idea (trend + seasonal + remainder, with the
seasonal component estimated from cycle-subseries) using centred moving averages
and cycle-subseries means, so that only pandas and numpy are required.
"""
from __future__ import annotations

import math
from typing import Dict

import numpy as np
import pandas as pd

WEEKDAY_PATTERN = (0.92, 0.92, 0.95, 0.98, 1.10, 1.28, 1.18)  # Mon..Sun, raw weights
HOLIDAY_MMDD = (
    "01-01", "02-10", "02-11", "02-12", "02-13", "02-14", "02-15", "02-16", "02-17",
)
HOLIDAY_MULTIPLIER = 1.35
SERIES_START = "2024-01-01"
SERIES_DAYS = 56
STL_PERIOD = 7
STL_INNER_ITERATIONS = 2


def build_order_series(base_orders: float, start: str = SERIES_START, days: int = SERIES_DAYS) -> pd.Series:
    """Build a daily order series around ``base_orders`` with weekday, weekend and holiday effects."""
    index = pd.date_range(start=start, periods=days, freq="D")
    pattern = np.array(WEEKDAY_PATTERN, dtype=float)
    pattern = pattern / pattern.mean()
    holidays = set(HOLIDAY_MMDD)
    values = []
    for i, day in enumerate(index):
        value = base_orders * pattern[day.dayofweek]
        if day.strftime("%m-%d") in holidays:
            value *= HOLIDAY_MULTIPLIER
        value *= 1.0 + 0.02 * math.sin(2.0 * math.pi * i / days)  # mild cyclical drift
        values.append(value)
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = STL_PERIOD) -> Dict[str, pd.Series]:
    """Decompose a daily series into trend, seasonal and remainder components."""
    values = series.astype(float)
    positions = values.index.dayofweek.to_numpy() if period == 7 else (
        np.arange(len(values)) % period
    )
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(STL_INNER_ITERATIONS):
        detrended = (values - trend).to_numpy()
        cycle_means = np.array(
            [detrended[positions == p].mean() if np.any(positions == p) else 0.0 for p in range(period)]
        )
        cycle_means = cycle_means - cycle_means.mean()  # seasonal component sums to zero
        seasonal = pd.Series(cycle_means[positions], index=values.index)
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
    remainder = values - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "resid": remainder}


def summarize_day_types(series: pd.Series, decomposition: Dict[str, pd.Series]) -> Dict[str, float]:
    """Summarise order volume for weekday, weekend and holiday periods."""
    trend = decomposition["trend"].dropna()
    level = float(trend.mean()) if len(trend) else float(series.mean())
    seasonal = decomposition["seasonal"]
    dow = series.index.dayofweek.to_numpy()
    seasonal_by_dow = seasonal.groupby(dow).mean()
    weekday_effect = float(seasonal_by_dow.loc[[0, 1, 2, 3, 4]].mean())
    weekend_effect = float(seasonal_by_dow.loc[[5, 6]].mean())
    holiday_mask = np.asarray(series.index.strftime("%m-%d").isin(list(HOLIDAY_MMDD)))
    holiday_values = series[holiday_mask]
    if len(holiday_values):
        holiday_orders = float(holiday_values.mean())
    else:
        holiday_orders = level * HOLIDAY_MULTIPLIER
    return {
        "weekday": round(level + weekday_effect, 2),
        "weekend": round(level + weekend_effect, 2),
        "holiday": round(holiday_orders, 2),
        "level": round(level, 2),
    }
