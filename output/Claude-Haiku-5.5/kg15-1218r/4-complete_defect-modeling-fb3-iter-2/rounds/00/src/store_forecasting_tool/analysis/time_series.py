"""STL-style seasonal-trend decomposition and demand fluctuation curves."""

from __future__ import annotations

import random

import numpy as np
import pandas as pd

from ..core.config import HOLIDAY_UPLIFT

# Relative weekday pattern (Monday..Sunday) used to synthesise a weekly history
WEEKDAY_PATTERN = (1.00, 0.96, 0.98, 1.02, 1.10, 1.28, 1.20)


def synthetic_history(weeks: int = 8, seed: int = 2024) -> list[float]:
    """Build a deterministic daily demand history (relative to a base of 1.0)."""
    rng = random.Random(seed)
    values = []
    for t in range(weeks * 7):
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(WEEKDAY_PATTERN[t % 7] * noise)
    return values


def _smooth_trend(series: pd.Series, period: int) -> np.ndarray:
    """Centered moving average followed by a 3-point smoother (STL low-pass step)."""
    moving = series.rolling(window=period, center=True, min_periods=1).mean()
    return moving.rolling(window=3, center=True, min_periods=1).mean().to_numpy()


def stl_decompose(values: list[float], period: int = 7, iterations: int = 3) -> dict:
    """Decompose a series into trend, seasonal and residual components.

    Implements an iterative STL-style procedure: the trend is extracted with a
    smoothing filter, the seasonal component is estimated from cycle-subseries
    means of the detrended data, and the two steps are alternated.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required for decomposition")

    positions = np.arange(n) % period
    trend = _smooth_trend(series, period)
    seasonal = np.zeros(n)
    seasonal_profile = np.zeros(period)

    for _ in range(max(1, iterations)):
        detrended = series.to_numpy() - trend
        profile = np.array([detrended[positions == p].mean() for p in range(period)])
        profile = profile - profile.mean()
        seasonal_profile = profile
        seasonal = profile[positions]
        deseasonalized = series.to_numpy() - seasonal
        trend = _smooth_trend(pd.Series(deseasonalized), period)

    residual = series.to_numpy() - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "seasonal_profile": seasonal_profile.tolist(),
        "residual": residual.tolist(),
    }


def estimate_weekly_multipliers(weeks: int = 8, seed: int = 2024) -> list[float]:
    """Return Monday..Sunday demand multipliers (mean close to 1.0)."""
    history = synthetic_history(weeks=weeks, seed=seed)
    result = stl_decompose(history, period=7)
    level = float(np.mean(result["trend"]))
    if level <= 0:
        level = 1.0
    return [1.0 + s / level for s in result["seasonal_profile"]]


def build_demand_curves(average_daily_orders: float) -> dict[str, list[float]]:
    """Generate weekday, weekend and holiday order volume fluctuation curves.

    weekday: Monday..Friday daily order volumes
    weekend: Saturday and Sunday daily order volumes
    holiday: weekend volumes multiplied by the holiday uplift
    """
    multipliers = estimate_weekly_multipliers()
    avg = float(average_daily_orders)
    weekday = [round(avg * multipliers[d], 2) for d in range(5)]
    weekend = [round(avg * multipliers[d], 2) for d in (5, 6)]
    holiday = [round(value * HOLIDAY_UPLIFT, 2) for value in weekend]
    return {"weekday": weekday, "weekend": weekend, "holiday": holiday}
