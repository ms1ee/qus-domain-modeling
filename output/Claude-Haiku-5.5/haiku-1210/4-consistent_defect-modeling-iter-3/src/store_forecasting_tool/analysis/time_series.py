"""Simplified STL-style decomposition producing period fluctuation curves.

The decomposition uses a centred moving average for the trend and
cycle-subseries means for the seasonal (weekly) component. Period types are
weekday, weekend and holiday.
"""
from __future__ import annotations

import functools
from typing import Dict, List

import pandas as pd

WEEK_LENGTH = 7
HISTORY_WEEKS = 8
WEEKDAY_PATTERN: List[float] = [0.92, 0.90, 0.94, 0.96, 1.08, 1.22, 1.18]
HISTORY_HOLIDAY_INDICES = (14, 15, 16)
HISTORY_HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_DAYS_PER_YEAR = 10
HISTORY_BASE_LEVEL = 100.0
PERIOD_TYPES = ("weekday", "weekend", "holiday")


def classify_day(index: int) -> str:
    """Classify a day index (day 0 is a Monday) into a period type."""
    if index in HISTORY_HOLIDAY_INDICES:
        return "holiday"
    return "weekend" if index % WEEK_LENGTH >= 5 else "weekday"


def build_synthetic_history() -> pd.Series:
    """Build a deterministic eight-week daily order history with a holiday spike."""
    values: List[float] = []
    for index in range(HISTORY_WEEKS * WEEK_LENGTH):
        value = HISTORY_BASE_LEVEL * WEEKDAY_PATTERN[index % WEEK_LENGTH]
        if index in HISTORY_HOLIDAY_INDICES:
            value *= HISTORY_HOLIDAY_MULTIPLIER
        values.append(value)
    return pd.Series(values, name="orders")


def stl_decompose(series: pd.Series, period: int = WEEK_LENGTH) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and residual components."""
    if period < 2 or len(series) < 2 * period:
        raise ValueError("Series is too short for the requested period.")

    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend

    sums = [0.0] * period
    counts = [0] * period
    for position, value in enumerate(detrended.tolist()):
        sums[position % period] += value
        counts[position % period] += 1
    means = [s / c if c else 0.0 for s, c in zip(sums, counts)]
    centre = sum(means) / period
    seasonal_cycle = [m - centre for m in means]

    seasonal = pd.Series(
        [seasonal_cycle[i % period] for i in range(len(series))],
        index=series.index,
        name="seasonal",
    )
    residual = series - trend - seasonal
    return pd.DataFrame(
        {"observed": series, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


@functools.lru_cache(maxsize=1)
def get_period_fluctuation_factors() -> Dict[str, float]:
    """Return volume multipliers for weekday, weekend and holiday.

    The raw multipliers come from the STL decomposition and are normalised so
    that the calendar-weighted average equals 1, keeping the average daily
    order volume unchanged.
    """
    history = build_synthetic_history()
    decomposition = stl_decompose(history)
    labels = [classify_day(i) for i in range(len(history))]

    observed = decomposition["observed"]
    seasonal = decomposition["seasonal"]
    trend_mean = float(decomposition["trend"].mean())
    non_holiday_mask = [label != "holiday" for label in labels]
    non_holiday_mean = float(observed[non_holiday_mask].mean())

    raw: Dict[str, float] = {}
    for period_type in PERIOD_TYPES:
        mask = [label == period_type for label in labels]
        if period_type == "holiday":
            raw[period_type] = float(observed[mask].mean()) / non_holiday_mean
        else:
            raw[period_type] = 1.0 + float(seasonal[mask].mean()) / trend_mean

    holiday_share = HOLIDAY_DAYS_PER_YEAR / 365.0
    weights = {
        "weekday": (5.0 / 7.0) * (1.0 - holiday_share),
        "weekend": (2.0 / 7.0) * (1.0 - holiday_share),
        "holiday": holiday_share,
    }
    blended = sum(raw[t] * weights[t] for t in PERIOD_TYPES)
    return {t: float(raw[t] / blended) for t in PERIOD_TYPES}
