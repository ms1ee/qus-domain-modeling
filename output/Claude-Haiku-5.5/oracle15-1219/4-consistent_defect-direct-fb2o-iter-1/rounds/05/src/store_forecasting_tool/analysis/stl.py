"""Simplified STL (Seasonal-Trend decomposition using Loess style) implementation.

Only pandas and numpy are used. The trend is estimated with repeated centred
moving averages and the seasonal component with cycle-subseries means, iterated
for the inner loop of STL. Used to derive weekday, weekend and holiday order
fluctuation curves.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SEASON_PERIOD = 7
DAY_PATTERN = (0.90, 0.88, 0.92, 0.95, 1.10, 1.22, 1.15)  # Mon..Sun reference pattern
HOLIDAY_DAY_OFFSETS = (14, 15, 16)  # three-day holiday inside the synthetic window
HOLIDAY_UPLIFT = 1.35
SYNTHETIC_WEEKS = 8
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    return pd.Series(values).rolling(window=window, center=True, min_periods=1).mean().to_numpy()


def stl_decompose(values, period: int = SEASON_PERIOD, inner_iterations: int = 3) -> dict:
    """Decompose a series into trend, seasonal and residual components."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if period < 2 or n < 2 * period:
        raise ValueError("Series must contain at least two full seasonal periods")

    seasonal = np.zeros(n)
    trend = np.full(n, y.mean())
    for _ in range(inner_iterations):
        deseasonalised = y - seasonal
        trend = _moving_average(deseasonalised, period)
        trend = _moving_average(trend, period)
        detrended = y - trend
        position_means = np.array([detrended[k::period].mean() for k in range(period)])
        position_means -= position_means.mean()
        seasonal = position_means[np.arange(n) % period]
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_fluctuation_curves() -> dict:
    """Build order fluctuation curves for weekdays, weekends and holidays.

    A synthetic multi-week demand series with the reference weekly pattern and a
    holiday uplift is decomposed with STL. The seasonal component gives the
    per-weekday factors (normalised to mean 1); the holiday factor is the ratio of
    holiday demand to ordinary demand.
    """
    days = SYNTHETIC_WEEKS * SEASON_PERIOD
    idx = np.arange(days)
    holiday_mask = np.isin(idx, HOLIDAY_DAY_OFFSETS)
    pattern = np.asarray(DAY_PATTERN)[idx % SEASON_PERIOD]
    series = pattern * np.where(holiday_mask, HOLIDAY_UPLIFT, 1.0)

    decomposition = stl_decompose(series)
    level = float(decomposition["trend"].mean())
    if level <= 0:
        raise ValueError("Non-positive demand level in fluctuation model")

    seasonal_by_day = decomposition["seasonal"][:SEASON_PERIOD]
    day_factors = (level + seasonal_by_day) / level
    day_factors = day_factors / day_factors.mean()

    holiday_factor = float(series[holiday_mask].mean() / series[~holiday_mask].mean())

    return {
        "day_factors": {DAY_NAMES[i]: float(day_factors[i]) for i in range(SEASON_PERIOD)},
        "weekday": float(day_factors[:5].mean()),
        "weekend": float(day_factors[5:].mean()),
        "holiday": holiday_factor,
    }
