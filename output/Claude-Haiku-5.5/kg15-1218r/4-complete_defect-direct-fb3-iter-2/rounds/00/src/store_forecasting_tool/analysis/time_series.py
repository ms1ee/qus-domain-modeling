"""Time-series generation and STL-style decomposition for daily order volumes.

The historical series is synthesised from the base daily order volume using a
weekly profile, a seasonal (annual) wave, holiday uplifts and deterministic
noise. It is then decomposed into trend, weekly seasonal and residual
components with an STL-style procedure (iterated cycle-subseries smoothing plus
centred moving-average trend). Fluctuation curves for weekdays, weekends and
holidays are derived from the decomposition.
"""

from __future__ import annotations

import math
import random
from datetime import date
from typing import Dict, List

import pandas as pd

WEEKDAY_PROFILE = (0.92, 0.90, 0.93, 0.96, 1.08, 1.18, 1.12)  # Mon..Sun
HOLIDAY_UPLIFT = 1.35
HOLIDAY_MONTH_DAYS = (
    (1, 1), (2, 10), (2, 11), (2, 12), (4, 4), (5, 1), (5, 2), (5, 3),
    (10, 1), (10, 2), (10, 3), (10, 4), (10, 5), (10, 6), (10, 7), (12, 25),
)
HISTORY_START = date(2023, 1, 1)
HISTORY_DAYS = 730
SEASONAL_AMPLITUDE = 0.08
NOISE_SD = 0.04
SEED = 42
STL_PERIOD = 7
STL_ITERATIONS = 2
METHOD_NAME = "STL-style decomposition (trend + weekly seasonal + holiday residual analysis)"


def is_holiday(day: date) -> bool:
    """Approximate fixed-date holiday calendar."""
    return (day.month, day.day) in HOLIDAY_MONTH_DAYS


def generate_order_history(base_daily_orders: float,
                           days: int = HISTORY_DAYS,
                           seed: int = SEED) -> pd.Series:
    """Synthesise a daily order history around the base daily order volume."""
    rng = random.Random(seed)
    index = pd.date_range(pd.Timestamp(HISTORY_START), periods=days, freq="D")
    values: List[float] = []
    for timestamp in index:
        day = timestamp.date()
        factor = WEEKDAY_PROFILE[day.weekday()]
        if is_holiday(day):
            factor *= HOLIDAY_UPLIFT
        seasonal = 1.0 + SEASONAL_AMPLITUDE * math.sin(2 * math.pi * day.timetuple().tm_yday / 365.0)
        noise = 1.0 + rng.gauss(0.0, NOISE_SD)
        values.append(max(0.0, base_daily_orders * factor * seasonal * noise))
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = STL_PERIOD,
                  iterations: int = STL_ITERATIONS) -> Dict[str, pd.Series]:
    """Decompose a daily series into trend, seasonal and residual components.

    Seasonal positions are the day-of-week of each observation. The procedure
    alternates between cycle-subseries smoothing (seasonal) and centred moving
    averages over two periods plus one (trend), following the STL structure.
    """
    y = series.astype(float)
    positions = pd.Series(y.index.dayofweek, index=y.index)
    trend_window = 2 * period + 1
    trend = y.rolling(trend_window, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(iterations):
        detrended = y - trend
        profile = detrended.groupby(positions).mean()
        profile = profile - profile.mean()
        seasonal = positions.map(profile).astype(float)
        deseasonalized = y - seasonal
        trend = deseasonalized.rolling(trend_window, center=True, min_periods=1).mean()
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_fluctuation_curves(base_daily_orders: float) -> Dict[str, object]:
    """Generate order fluctuation curves for weekdays, weekends and holidays.

    The curves are scaled so that the long-run average equals the base daily
    order volume.
    """
    base = float(base_daily_orders)
    if base <= 0:
        return {
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "weekly_order_curve": [0.0] * 7,
            "fluctuation_method": METHOD_NAME,
        }

    history = generate_order_history(base)
    parts = stl_decompose(history)
    fitted = (parts["trend"] + parts["seasonal"]).clip(lower=1e-9)
    level = float(fitted.mean())

    dow = pd.Series(history.index.dayofweek, index=history.index)
    profile = fitted.groupby(dow).mean() / level
    weekly_curve = [round(base * float(profile.get(day, 1.0)), 2) for day in range(7)]

    holiday_mask = pd.Series([is_holiday(ts.date()) for ts in history.index], index=history.index)
    ratio = history / fitted
    holiday_multiplier = float(ratio[holiday_mask].mean() / ratio[~holiday_mask].mean())

    weekday_orders = sum(weekly_curve[:5]) / 5.0
    weekend_orders = sum(weekly_curve[5:]) / 2.0
    holiday_orders = base * holiday_multiplier

    return {
        "weekday_orders": round(weekday_orders, 2),
        "weekend_orders": round(weekend_orders, 2),
        "holiday_orders": round(holiday_orders, 2),
        "weekly_order_curve": weekly_curve,
        "fluctuation_method": METHOD_NAME,
    }
