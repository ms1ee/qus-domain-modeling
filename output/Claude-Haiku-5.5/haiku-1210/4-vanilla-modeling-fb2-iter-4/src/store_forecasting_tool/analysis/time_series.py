"""STL-style seasonal-trend decomposition used for order fluctuation curves.

The decomposition follows the STL idea (trend + seasonal + remainder) with
moving-average smoothing in place of LOESS and robust bisquare reweighting.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict

import numpy as np
import pandas as pd

WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_BASE_PROFILE = (0.92, 0.90, 0.94, 0.97, 1.08, 1.22, 1.10)
HOLIDAY_MULTIPLIER = 1.30
DEFAULT_HOLIDAY_DATES = ("2024-01-01", "2024-01-15")
HISTORY_START = "2024-01-01"
HISTORY_DAYS = 28
SEASON_PERIOD = 7


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    return pd.Series(values).rolling(window, center=True, min_periods=1).mean().to_numpy()


def stl_decompose(values, period: int = SEASON_PERIOD, iterations: int = 2) -> Dict[str, np.ndarray]:
    """Decompose a series into trend, seasonal and residual components."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if period < 2 or n < 2 * period:
        raise ValueError("Series must cover at least two full seasonal periods.")
    robust = np.ones(n)
    trend = _moving_average(y, period)
    seasonal = np.zeros(n)
    for _ in range(iterations + 1):
        detrended = y - trend
        phase_means = np.zeros(period)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            weights = robust[idx]
            total = weights.sum()
            phase_means[phase] = float(np.dot(weights, detrended[idx]) / total) if total > 0 else 0.0
        phase_means -= phase_means.mean()
        seasonal = phase_means[np.arange(n) % period]
        trend = _moving_average(y - seasonal, period)
        residual = y - trend - seasonal
        scale = 6.0 * float(np.median(np.abs(residual)))
        if scale <= 0:
            break
        u = residual / scale
        robust = np.where(np.abs(u) < 1.0, (1.0 - u ** 2) ** 2, 0.0)
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def decompose_series(series: pd.Series, period: int = SEASON_PERIOD) -> Dict[str, np.ndarray]:
    return stl_decompose(series.to_numpy(dtype=float), period=period)


@lru_cache(maxsize=8)
def build_fluctuation_profile(holiday_dates: tuple = DEFAULT_HOLIDAY_DATES) -> dict:
    """Build weekday / weekend / holiday fluctuation indices from a 4-week history.

    The history is a base weekly pattern with holiday uplift; STL decomposition
    separates the weekly seasonal component, from which the period indices are derived.
    The returned dict must be treated as read-only.
    """
    index = pd.date_range(HISTORY_START, periods=HISTORY_DAYS, freq="D")
    dow = np.asarray(index.dayofweek)
    holiday_mask = np.asarray(index.isin(pd.to_datetime(list(holiday_dates))))
    base_profile = np.asarray(WEEKDAY_BASE_PROFILE)[dow]
    values = 100.0 * base_profile * np.where(holiday_mask, HOLIDAY_MULTIPLIER, 1.0)
    series = pd.Series(values, index=index, name="orders")

    parts = decompose_series(series, period=SEASON_PERIOD)
    seasonal = parts["seasonal"]
    level = float(np.mean(values - seasonal))
    weekly_seasonal = np.array([float(np.mean(seasonal[dow == d])) for d in range(7)])
    weekly_index = 1.0 + weekly_seasonal / level

    deseasonalised = values - seasonal
    non_holiday_level = float(np.mean(deseasonalised[~holiday_mask])) if (~holiday_mask).any() else level
    holiday_level = float(np.mean(deseasonalised[holiday_mask])) if holiday_mask.any() else non_holiday_level
    holiday_index = holiday_level / non_holiday_level if non_holiday_level else 1.0

    period_index = {
        "weekday": float(np.mean(weekly_index[:5])),
        "weekend": float(np.mean(weekly_index[5:])),
        "holiday": float(holiday_index),
    }
    return {
        "labels": list(WEEKDAY_LABELS),
        "weekly_index": weekly_index.tolist(),
        "period_index": period_index,
    }


def normalise_period_coefficients(period_index: Dict[str, float]) -> Dict[str, float]:
    """Scale period indices so that a standard week (5 weekdays + 2 weekend days) averages 1."""
    weekday = float(period_index["weekday"])
    weekend = float(period_index["weekend"])
    holiday = float(period_index["holiday"])
    weekly_mean = (5.0 * weekday + 2.0 * weekend) / 7.0
    if weekly_mean <= 0:
        return {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0}
    return {
        "weekday": weekday / weekly_mean,
        "weekend": weekend / weekly_mean,
        "holiday": holiday / weekly_mean,
    }
