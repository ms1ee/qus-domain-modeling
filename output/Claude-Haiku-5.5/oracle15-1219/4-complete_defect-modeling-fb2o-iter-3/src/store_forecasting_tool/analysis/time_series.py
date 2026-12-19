"""STL-style time series decomposition and weekday/weekend/holiday volume curves."""

from __future__ import annotations

import math
import random
from typing import Dict, List

import pandas as pd

DAY_OF_WEEK_PATTERN = (0.88, 0.90, 0.92, 0.95, 1.05, 1.25, 1.20)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_OFFSETS = (21, 22, 23)  # three-day holiday at the end of each four-week cycle
NOISE_SIGMA = 0.03


def is_holiday(day_index: int) -> bool:
    return (day_index % HOLIDAY_CYCLE_DAYS) in HOLIDAY_OFFSETS


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    This is a lightweight STL-style decomposition: the trend is a centered
    moving average, the seasonal component is the mean detrended value at each
    position within the cycle, and the two are refined iteratively.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    y = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(y)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    positions = pd.Series([i % period for i in range(n)])
    trend = y.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(iterations):
        detrended = y - trend
        seasonal = detrended.groupby(positions).transform("mean")
        seasonal = seasonal - seasonal.mean()
        deseasonalized = y - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = y - trend - seasonal
    return pd.DataFrame(
        {"observed": y, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_volume_curves(average_daily_orders: float, weeks: int = 8, seed: int = 2024) -> Dict[str, object]:
    """Build order volume fluctuation curves for weekday, weekend and holiday periods.

    A synthetic history centred on ``average_daily_orders`` is generated from the
    day-of-week pattern, holiday effects and deterministic noise. The history is
    decomposed with STL-style decomposition and the resulting period factors are
    applied to the average daily order volume.
    """
    average = max(0.0, float(average_daily_orders))
    if average <= 0:
        return {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0, "daily_profile": [0.0] * 7}

    rng = random.Random(seed)
    n = weeks * 7
    values: List[float] = []
    for i in range(n):
        multiplier = DAY_OF_WEEK_PATTERN[i % 7]
        if is_holiday(i):
            multiplier *= HOLIDAY_MULTIPLIER
        noise = 1.0 + rng.gauss(0.0, NOISE_SIGMA)
        values.append(average * multiplier * noise)

    series = pd.Series(values, dtype=float)
    decomposed = stl_decompose(series, period=7)
    ratio = (series / decomposed["trend"]).replace([math.inf, -math.inf], math.nan)
    ratio = ratio.fillna(1.0)

    positions = pd.Series([i % 7 for i in range(n)])
    dow_means = ratio.groupby(positions).mean().reindex(range(7)).fillna(1.0)
    dow_means = dow_means / dow_means.mean()

    holiday_mask = pd.Series([is_holiday(i) for i in range(n)])
    holiday_mean = ratio[holiday_mask].mean()
    overall_mean = ratio.mean()
    holiday_factor = float(holiday_mean / overall_mean) if overall_mean else 1.0
    holiday_factor = max(holiday_factor, 1.0)

    weekday_factor = float(dow_means.iloc[0:5].mean())
    weekend_factor = float(dow_means.iloc[5:7].mean())

    return {
        "weekday": average * weekday_factor,
        "weekend": average * weekend_factor,
        "holiday": average * holiday_factor,
        "daily_profile": [average * float(dow_means.iloc[d]) for d in range(7)],
    }
