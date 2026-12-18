"""STL-style weekly decomposition producing day-type fluctuation curves.

statsmodels is not available, so the decomposition follows the structure of
STL (Seasonal-Trend decomposition using Loess) with simpler robust components:

    trend     - centred 7-day moving average computed on holiday-free values
    seasonal  - median of detrended values per weekday, normalised to mean 1
    holiday   - median of holiday ratios after removing the weekday seasonal part
    remainder - whatever is left after trend, seasonal and holiday effects

The decomposition runs on a deterministic synthetic order-index history so that
results are reproducible across runs.
"""
from __future__ import annotations

import math
import statistics
from functools import lru_cache

import pandas as pd

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
HISTORY_START = "2024-01-01"
HISTORY_DAYS = 112
HOLIDAY_INDEXES = frozenset({10, 11, 12, 45, 46, 80, 81})

_TRUE_WEEKLY_PROFILE = (0.90, 0.88, 0.92, 0.95, 1.10, 1.25, 1.20)
_TRUE_HOLIDAY_FACTOR = 1.35
_TREND_GROWTH = 0.0008
_WOBBLE = 0.02


def _synthetic_history() -> tuple[pd.Series, pd.Series]:
    """Build a deterministic daily order-index history and its holiday mask."""
    idx = pd.date_range(HISTORY_START, periods=HISTORY_DAYS, freq="D")
    values: list[float] = []
    holiday_flags: list[bool] = []
    for i, ts in enumerate(idx):
        is_holiday = i in HOLIDAY_INDEXES
        level = (
            100.0
            * (1.0 + _TREND_GROWTH * i)
            * _TRUE_WEEKLY_PROFILE[ts.dayofweek]
            * (1.0 + _WOBBLE * math.sin(1.7 * i))
        )
        if is_holiday:
            level *= _TRUE_HOLIDAY_FACTOR
        values.append(level)
        holiday_flags.append(is_holiday)
    series = pd.Series(values, index=idx, name="orders_index")
    mask = pd.Series(holiday_flags, index=idx, name="is_holiday", dtype=bool)
    return series, mask


@lru_cache(maxsize=1)
def _decompose() -> tuple[tuple[float, ...], float]:
    """Run the decomposition once and cache (weekday factors, holiday factor)."""
    y, holiday_mask = _synthetic_history()

    # Robust trend: holidays are excluded from the moving average.
    y_regular = y.where(~holiday_mask)
    trend = y_regular.rolling(window=7, center=True, min_periods=4).mean()

    ratio = (y / trend).dropna()
    is_holiday = holiday_mask.reindex(ratio.index).astype(bool)

    # Seasonal component: median (robust) per weekday over regular days.
    regular = ratio[~is_holiday]
    raw = regular.groupby(regular.index.dayofweek).median().reindex(range(7))
    seasonal = raw / raw.mean()

    # Holiday component: holiday ratios after removing weekday seasonality.
    holiday_ratios = ratio[is_holiday]
    adjusted = [
        float(r) / float(seasonal.loc[int(d)])
        for r, d in zip(holiday_ratios.tolist(), holiday_ratios.index.dayofweek)
    ]
    holiday_factor = statistics.median(adjusted) if adjusted else 1.0

    factors = tuple(float(seasonal.loc[d]) for d in range(7))
    return factors, round(float(holiday_factor), 4)


def decompose_weekly_pattern() -> dict:
    """Return the weekly fluctuation pattern derived from the decomposition.

    Returns:
        dict with keys:
            day_names      - list of 7 weekday names (Monday first)
            day_factors    - list of 7 multipliers with mean exactly 1.0
            weekday_factor - mean multiplier over Monday-Friday
            weekend_factor - mean multiplier over Saturday-Sunday
            holiday_factor - multiplier applied on public holidays
    """
    factors, holiday_factor = _decompose()
    day_factors = list(factors)
    return {
        "day_names": list(DAY_NAMES),
        "day_factors": day_factors,
        "weekday_factor": statistics.fmean(day_factors[:5]),
        "weekend_factor": statistics.fmean(day_factors[5:]),
        "holiday_factor": holiday_factor,
    }
