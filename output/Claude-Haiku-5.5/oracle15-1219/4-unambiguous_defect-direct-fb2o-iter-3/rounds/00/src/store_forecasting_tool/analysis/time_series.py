"""STL-style time series decomposition and period fluctuation curves.

Implements a seasonal-trend decomposition (STL-style: iterative trend smoothing
and cycle-subseries seasonal estimation) using numpy and pandas only.
"""
from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

WEEKLY_PATTERN = [1.00, 0.98, 1.02, 1.00, 1.08, 1.28, 1.22]  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.35


def _smooth_trend(series: np.ndarray, period: int) -> np.ndarray:
    s = pd.Series(series)
    if period % 2 == 1:
        ma = s.rolling(period, center=True).mean()
    else:
        ma = s.rolling(period, center=True).mean().rolling(2, center=True).mean()
    ma = ma.bfill().ffill()
    return ma.rolling(3, center=True, min_periods=1).mean().to_numpy()


def _smooth_seasonal(detrended: np.ndarray, period: int) -> np.ndarray:
    idx = np.arange(detrended.size) % period
    means = np.array([detrended[idx == k].mean() for k in range(period)])
    means = means - means.mean()
    return means[idx]


def stl_decompose(values: Iterable[float], period: int = 7, iterations: int = 2) -> dict[str, np.ndarray]:
    """Decompose a series into trend, seasonal and remainder components."""
    y = np.asarray(list(values), dtype=float)
    if period < 2:
        raise ValueError("period must be at least 2")
    if y.size < 2 * period:
        raise ValueError("series must contain at least two full cycles")

    seasonal = np.zeros(y.size)
    trend = np.zeros(y.size)
    for _ in range(iterations):
        trend = _smooth_trend(y - seasonal, period)
        seasonal = _smooth_seasonal(y - trend, period)
    remainder = y - trend - seasonal
    return {"observed": y, "trend": trend, "seasonal": seasonal, "remainder": remainder}


def build_fluctuation_profile(
    base_daily_orders: float,
    horizon_days: int = 28,
    holiday_days: Iterable[int] = (5, 6, 7),
    history_weeks: int = 8,
    seed: int = 42,
) -> dict:
    """Build order fluctuation factors for weekdays, weekends and holidays.

    A synthetic history with weekly seasonality, gentle trend and noise is
    decomposed with STL; the weekday seasonal component gives the factors.
    The curve covers `horizon_days` days starting on a Monday.
    """
    n = history_weeks * 7
    t = np.arange(n)
    rng = np.random.default_rng(seed)
    pattern = np.array(WEEKLY_PATTERN)[t % 7]
    trend = 1.0 + 0.002 * t
    noise = rng.normal(0.0, 0.01, n)
    history = 100.0 * pattern * trend * (1.0 + noise)

    decomp = stl_decompose(history, period=7)
    level = float(history.mean())
    weekly_seasonal = decomp["seasonal"][:7]
    factors = 1.0 + weekly_seasonal / level
    factors = factors / factors.mean()

    weekday_factor = float(factors[:5].mean())
    weekend_factor = float(factors[5:7].mean())
    holiday_factor = weekend_factor * HOLIDAY_MULTIPLIER

    base = max(0.0, float(base_daily_orders))
    holiday_set = {int(d) for d in holiday_days}
    curve_days = list(range(horizon_days))
    curve = []
    for day in curve_days:
        if day in holiday_set:
            factor = holiday_factor
        else:
            factor = float(factors[day % 7])
        curve.append(base * factor)

    return {
        "weekday": base * weekday_factor,
        "weekend": base * weekend_factor,
        "holiday": base * holiday_factor,
        "weekday_factor": weekday_factor,
        "weekend_factor": weekend_factor,
        "holiday_factor": holiday_factor,
        "weekly_factors": [float(f) for f in factors],
        "curve_days": curve_days,
        "curve": [float(c) for c in curve],
    }
