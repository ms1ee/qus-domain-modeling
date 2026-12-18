"""STL-style seasonal-trend decomposition producing weekday/weekend/holiday curves."""

from __future__ import annotations

import copy
import random
from datetime import date
from functools import lru_cache
from typing import Dict

import pandas as pd

HISTORY_START = date(2024, 1, 1)
HISTORY_WEEKS = 8
SEASONAL_PERIOD = 7
HOLIDAY_DATES = (date(2024, 1, 15), date(2024, 2, 10))
WEEKDAY_PATTERN = (0.95, 0.94, 0.96, 1.00, 1.08, 1.24, 1.20)  # Mon..Sun
HOLIDAY_LIFT = 1.45
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_SHARE = 5 / 7
WEEKEND_SHARE = 2 / 7
RANDOM_SEED = 20240101


def generate_order_history(seed: int = RANDOM_SEED) -> pd.Series:
    """Generate a deterministic eight-week daily order history used as the seasonal basis."""
    rng = random.Random(seed)
    index = pd.date_range(
        start=pd.Timestamp(HISTORY_START), periods=HISTORY_WEEKS * 7, freq="D"
    )
    holidays = set(pd.to_datetime(list(HOLIDAY_DATES)))
    values = []
    for i, stamp in enumerate(index):
        value = 100.0 * (1.0 + 0.003 * i) * WEEKDAY_PATTERN[stamp.dayofweek]
        if stamp in holidays:
            value *= HOLIDAY_LIFT
        value *= 1.0 + rng.uniform(-0.03, 0.03)
        values.append(value)
    return pd.Series(values, index=index, name="orders")


def decompose_series(
    series: pd.Series, holiday_mask: pd.Series, period: int = SEASONAL_PERIOD
) -> Dict[str, object]:
    """Classical multiplicative STL-style decomposition.

    Trend: centred moving average over one period.
    Seasonal: average detrended ratio per weekday over non-holiday days.
    Holiday factor: average ratio of holiday observations to trend*seasonal.
    """
    trend = series.rolling(window=period, center=True, min_periods=period).mean()
    trend = trend.bfill().ffill()
    detrended = series / trend

    weekday = pd.Series(series.index.dayofweek, index=series.index)
    regular = ~holiday_mask
    seasonal_by_weekday = detrended[regular].groupby(weekday[regular]).mean()
    seasonal_by_weekday = seasonal_by_weekday / seasonal_by_weekday.mean()
    seasonal = weekday.map(seasonal_by_weekday).astype(float)

    if holiday_mask.any():
        holiday_ratio = float(
            (series[holiday_mask] / (trend[holiday_mask] * seasonal[holiday_mask])).mean()
        )
    else:
        holiday_ratio = 1.0

    remainder = series / (trend * seasonal)
    return {
        "trend": trend,
        "seasonal": seasonal,
        "remainder": remainder,
        "seasonal_by_weekday": seasonal_by_weekday,
        "holiday_factor": holiday_ratio,
    }


@lru_cache(maxsize=1)
def _cached_curves() -> Dict[str, object]:
    history = generate_order_history()
    holiday_stamps = pd.DatetimeIndex(pd.to_datetime(list(HOLIDAY_DATES)))
    holiday_mask = pd.Series(history.index.isin(holiday_stamps), index=history.index)
    parts = decompose_series(history, holiday_mask)
    by_weekday = parts["seasonal_by_weekday"]

    weekday_raw = float(by_weekday.reindex(range(5)).mean())
    weekend_raw = float(by_weekday.reindex([5, 6]).mean())
    holiday_raw = float(parts["holiday_factor"])
    normalizer = WEEKDAY_SHARE * weekday_raw + WEEKEND_SHARE * weekend_raw

    daily = {
        DAY_NAMES[d]: float(by_weekday.get(d, 1.0)) / normalizer for d in range(7)
    }
    return {
        "weekday": weekday_raw / normalizer,
        "weekend": weekend_raw / normalizer,
        "holiday": holiday_raw / normalizer,
        "daily": daily,
    }


def get_fluctuation_curves() -> Dict[str, object]:
    """Return order fluctuation factors (mean over a week equals 1.0).

    Keys: 'weekday', 'weekend', 'holiday' (floats) and 'daily' (dict Mon..Sun -> float).
    """
    return copy.deepcopy(_cached_curves())
