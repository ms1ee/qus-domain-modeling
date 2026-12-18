"""STL-style time-series decomposition and day-type fluctuation curves."""

from __future__ import annotations

import math
import random
from datetime import date
from typing import Callable, Sequence

import pandas as pd

WEEKDAY_PATTERN = (0.92, 0.90, 0.93, 0.95, 1.12, 1.28, 1.22)  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.35
# Holiday windows as (MM-DD start, MM-DD end), inclusive.
HOLIDAY_WINDOWS = (
    ("01-01", "01-01"),
    ("02-10", "02-17"),
    ("04-04", "04-06"),
    ("05-01", "05-05"),
    ("06-10", "06-10"),
    ("09-15", "09-17"),
    ("10-01", "10-07"),
    ("12-25", "12-25"),
)
SYNTHETIC_YEAR = 2024


def is_holiday(day: date | pd.Timestamp) -> bool:
    """Return True when ``day`` falls inside one of the holiday windows."""
    key = day.strftime("%m-%d")
    return any(start <= key <= end for start, end in HOLIDAY_WINDOWS)


def _cycle_subseries_means(detrended: pd.Series, period: int) -> pd.Series:
    """Average each cycle-subseries and centre the seasonal pattern around zero."""
    means = [float(detrended.iloc[phase::period].mean()) for phase in range(period)]
    centre = sum(means) / len(means)
    pattern = [m - centre for m in means]
    return pd.Series(
        [pattern[i % period] for i in range(len(detrended))],
        index=detrended.index,
        dtype=float,
    )


def stl_decompose(
    values: Sequence[float],
    period: int = 7,
    iterations: int = 3,
    exclude: Sequence[bool] | None = None,
) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    This is an STL-style iterative decomposition: a double moving-average trend,
    cycle-subseries seasonal smoothing, and a robust outlier step that replaces
    extreme or excluded points (e.g. holidays) by their fitted values in later
    passes so that spikes do not leak into the trend.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")
    if exclude is not None and len(exclude) != n:
        raise ValueError("exclude must have the same length as values")

    if exclude is None:
        excluded = pd.Series(False, index=series.index)
    else:
        excluded = pd.Series([bool(x) for x in exclude], index=series.index)

    window = period if period % 2 == 1 else period + 1
    working = series
    trend = series.copy()
    seasonal = pd.Series(0.0, index=series.index)

    for _ in range(max(1, iterations)):
        trend = working.rolling(window, center=True, min_periods=1).mean()
        trend = trend.rolling(window, center=True, min_periods=1).mean()
        seasonal = _cycle_subseries_means(working - trend, period)
        fitted = trend + seasonal

        remainder = series - fitted
        limit = 6.0 * float(remainder.abs().median())
        if limit > 0:
            outlier = excluded | (remainder.abs() > limit)
        else:
            outlier = excluded.copy()
        working = series.where(~outlier, fitted)

    remainder = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "remainder": [float(v) for v in remainder.tolist()],
    }


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 1.0


def build_fluctuation_curves(base_orders: float, seed: int = 42) -> dict[str, object]:
    """Generate weekday / weekend / holiday order curves from a base daily volume.

    A deterministic synthetic daily history for one year is built from the
    weekday pattern, holiday windows, a mild annual cycle and small noise. The
    history is decomposed with STL, the day-type ratios to the trend are
    extracted, and they are normalised so that the average over the year equals
    the base volume.
    """
    base = max(0.0, float(base_orders))
    dates = pd.date_range(f"{SYNTHETIC_YEAR}-01-01", f"{SYNTHETIC_YEAR}-12-31", freq="D")
    rng = random.Random(seed)

    holiday_flags = [is_holiday(d) for d in dates]
    history: list[float] = []
    for day, holiday in zip(dates, holiday_flags):
        weekday_factor = WEEKDAY_PATTERN[day.dayofweek]
        season = 1.0 + 0.04 * math.sin(2.0 * math.pi * day.dayofyear / 365.0)
        holiday_factor = HOLIDAY_MULTIPLIER if holiday else 1.0
        noise = max(0.5, rng.gauss(1.0, 0.03))
        history.append(base * weekday_factor * season * holiday_factor * noise)

    decomposition = stl_decompose(history, period=7, exclude=holiday_flags)
    trend = decomposition["trend"]
    ratios = [h / t if t > 1e-9 else 1.0 for h, t in zip(history, trend)]
    overall = _mean(ratios) or 1.0

    def factor(predicate: Callable[[pd.Timestamp, bool], bool]) -> float:
        selected = [r for r, d, h in zip(ratios, dates, holiday_flags) if predicate(d, h)]
        if not selected:
            return 1.0
        return _mean(selected) / overall

    weekday_factor = factor(lambda d, h: not h and d.dayofweek < 5)
    weekend_factor = factor(lambda d, h: not h and d.dayofweek >= 5)
    holiday_factor = factor(lambda d, h: h)
    day_of_week_factors = [
        round(factor(lambda d, h, k=k: not h and d.dayofweek == k), 4) for k in range(7)
    ]

    monthly_factors = []
    for month in range(1, 13):
        selected = [r for r, d in zip(ratios, dates) if d.month == month]
        monthly_factors.append(round(_mean(selected) / overall, 4))

    return {
        "base_orders": base,
        "weekday_factor": round(weekday_factor, 4),
        "weekend_factor": round(weekend_factor, 4),
        "holiday_factor": round(holiday_factor, 4),
        "weekday_orders": base * weekday_factor,
        "weekend_orders": base * weekend_factor,
        "holiday_orders": base * holiday_factor,
        "day_of_week_factors": day_of_week_factors,
        "monthly_curve": [base * f for f in monthly_factors],
    }
