"""Time series fluctuation analysis.

Implements an STL-style decomposition (observed = trend + seasonal + remainder)
with pure pandas/numpy: the LOESS smoothers of classic STL are replaced by
centered moving averages, and holiday days can be excluded from trend
estimation (a robustness step). Output is a weekly fluctuation profile and
period factors for weekdays, weekends and holidays.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

from ..core.project_models import normalize_circle_type

SERIES_START = "2024-01-01"
SERIES_DAYS = 119  # 17 weeks of synthetic daily history
SEASONAL_PERIOD = 7

# Sample holiday calendar used to represent holiday effects in the history.
HOLIDAY_DATES = [
    "2024-02-10", "2024-02-11", "2024-02-12", "2024-02-13",
    "2024-02-14", "2024-02-15", "2024-02-16", "2024-02-17",
    "2024-04-04", "2024-04-05", "2024-04-06",
]
HOLIDAY_UPLIFT = 1.35

# Day-of-week (Mon..Sun) demand profiles per business district type.
WEEKDAY_PROFILES = {
    "office": [1.15, 1.15, 1.15, 1.12, 1.05, 0.70, 0.60],
    "commercial": [0.95, 0.95, 1.00, 1.00, 1.10, 1.25, 1.20],
    "residential": [0.95, 0.95, 0.97, 1.00, 1.05, 1.15, 1.10],
    "tourist": [0.85, 0.85, 0.90, 0.95, 1.10, 1.35, 1.30],
    "campus": [1.05, 1.10, 1.10, 1.05, 0.95, 0.85, 0.80],
    "default": [0.95, 0.95, 1.00, 1.00, 1.05, 1.10, 1.05],
}


def _holiday_mask(index: pd.DatetimeIndex) -> np.ndarray:
    labels = index.strftime("%Y-%m-%d")
    return np.asarray(labels.isin(HOLIDAY_DATES), dtype=bool)


def build_synthetic_order_series(
    circle_type, days: int = SERIES_DAYS, start: str = SERIES_START
) -> pd.Series:
    """Build a deterministic daily order history shaped by district type."""
    index = pd.date_range(start=start, periods=days, freq="D")
    profile = np.asarray(
        WEEKDAY_PROFILES.get(normalize_circle_type(circle_type), WEEKDAY_PROFILES["default"]),
        dtype=float,
    )
    t = np.arange(days, dtype=float)
    dow_effect = profile[np.asarray(index.dayofweek)]
    growth = 1.0 + 0.001 * t
    wobble = 1.0 + 0.03 * np.sin(2.0 * np.pi * t / 11.0)
    holiday = np.where(_holiday_mask(index), HOLIDAY_UPLIFT, 1.0)
    values = 100.0 * dow_effect * growth * wobble * holiday
    return pd.Series(values, index=index, name="orders")


def stl_decompose(
    series: pd.Series,
    period: int = SEASONAL_PERIOD,
    iterations: int = 2,
    exclude_mask=None,
) -> pd.DataFrame:
    """STL-style decomposition into observed, trend, seasonal and remainder.

    exclude_mask marks observations (e.g. holidays) that are ignored when
    estimating the trend, so that one-off spikes do not distort the level.
    """
    values = series.to_numpy(dtype=float)
    n = values.size
    positions = np.arange(n) % period
    mask = np.zeros(n, dtype=bool) if exclude_mask is None else np.asarray(exclude_mask, dtype=bool)
    keep = ~mask

    seasonal = np.zeros(n)
    trend = values.copy()
    for _ in range(iterations):
        deseasoned = pd.Series(values - seasonal)
        work = deseasoned.where(keep)
        smoothed = work.rolling(window=period, center=True, min_periods=1).mean()
        smoothed = smoothed.rolling(window=3, center=True, min_periods=1).mean()
        trend = smoothed.interpolate(limit_direction="both").to_numpy()

        detrended = values - trend
        cycle_means = (
            pd.Series(detrended[keep])
            .groupby(positions[keep])
            .mean()
            .reindex(range(period))
            .fillna(0.0)
            .to_numpy()
        )
        cycle = cycle_means[positions]
        seasonal = cycle - cycle_means.mean()

    remainder = values - trend - seasonal
    return pd.DataFrame(
        {
            "observed": values,
            "trend": trend,
            "seasonal": seasonal,
            "remainder": remainder,
        },
        index=series.index,
    )


def build_fluctuation_profile(circle_type) -> Dict[str, object]:
    """Return the weekly fluctuation profile and period factors.

    daily_profile: 7 multiplicative factors (Mon..Sun) with mean 1.
    weekday_factor: mean factor of Mon-Fri relative to an average day.
    weekend_factor: mean factor of Sat-Sun relative to an average day.
    holiday_factor: multiplicative uplift on holiday days.
    """
    series = build_synthetic_order_series(circle_type)
    holiday = _holiday_mask(series.index)
    decomposition = stl_decompose(series, period=SEASONAL_PERIOD, exclude_mask=holiday)

    values = series.to_numpy(dtype=float)
    trend = decomposition["trend"].to_numpy(dtype=float)
    dow = np.asarray(series.index.dayofweek)
    ratio = values / np.maximum(trend, 1e-9)

    regular = ~holiday
    raw = (
        pd.Series(ratio[regular])
        .groupby(dow[regular])
        .mean()
        .reindex(range(7))
        .fillna(1.0)
        .to_numpy()
    )
    profile = raw / raw.mean()

    if holiday.any():
        holiday_values = values[holiday] / (trend[holiday] * profile[dow[holiday]])
        holiday_factor = float(np.mean(holiday_values))
    else:
        holiday_factor = 1.0

    return {
        "daily_profile": [float(x) for x in profile],
        "weekday_factor": float(profile[:5].mean()),
        "weekend_factor": float(profile[5:].mean()),
        "holiday_factor": holiday_factor,
    }
