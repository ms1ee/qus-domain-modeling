"""Simplified STL-style time series decomposition and order fluctuation curves."""
from __future__ import annotations

from typing import Dict, Iterable, List, Sequence

import numpy as np
import pandas as pd

# Relative demand by day of week, Monday..Sunday (raw, normalized later).
DAY_OF_WEEK_FACTORS: tuple = (0.92, 0.90, 0.93, 0.95, 1.05, 1.25, 1.20)
HOLIDAY_FACTOR: float = 1.30
DEFAULT_WEEKS: int = 4
DEFAULT_HOLIDAY_DAYS: tuple = (9, 10, 11)  # zero-based day indices in the window


def _centered_moving_average(values: np.ndarray, period: int) -> np.ndarray:
    series = pd.Series(values, dtype=float)
    if period % 2 == 0:
        smoothed = series.rolling(period, center=True).mean().rolling(2, center=True).mean()
    else:
        smoothed = series.rolling(period, center=True).mean()
    smoothed = smoothed.interpolate(limit_direction="both")
    return smoothed.bfill().ffill().to_numpy(dtype=float)


def stl_decompose(
    values: Sequence[float], period: int = 7, robust_iterations: int = 2
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Implements an STL-like loop: moving-average trend, cycle-subseries means
    for the seasonal component, and bisquare robustness weights that down-weight
    outliers (e.g. holidays) when estimating the seasonal pattern.
    """
    y = np.asarray(list(values), dtype=float)
    n = y.size
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    weights = np.ones(n)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(robust_iterations + 1):
        trend = _centered_moving_average(y - seasonal, period)
        detrended = y - trend
        cycle = np.zeros(period)
        for k in range(period):
            idx = np.arange(k, n, period)
            w = weights[idx]
            if w.sum() > 0:
                cycle[k] = np.average(detrended[idx], weights=w)
            else:
                cycle[k] = detrended[idx].mean()
        cycle -= cycle.mean()
        seasonal = cycle[np.arange(n) % period]
        residual = y - trend - seasonal
        scale = 6.0 * np.median(np.abs(residual))
        if scale <= 1e-12:
            weights = np.ones(n)
            break
        u = residual / scale
        weights = np.where(np.abs(u) < 1.0, (1.0 - u ** 2) ** 2, 0.0)

    residual = y - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
    }


def _round_list(values: Iterable[float]) -> List[float]:
    return [round(float(v), 2) for v in values]


def build_fluctuation_curves(
    base_orders: float,
    weeks: int = DEFAULT_WEEKS,
    holiday_days: Iterable[int] = DEFAULT_HOLIDAY_DAYS,
) -> Dict[str, object]:
    """Generate order volume fluctuation curves for weekdays, weekends and holidays.

    A simulated daily series around ``base_orders`` is built from day-of-week and
    holiday factors, decomposed with STL, and summarized per period type.
    The average daily order volume over the window equals ``base_orders``.
    """
    base = max(float(base_orders), 0.0)
    n_days = max(int(weeks), 2) * 7
    holidays = {int(d) for d in holiday_days if 0 <= int(d) < n_days}

    raw = np.array(
        [
            DAY_OF_WEEK_FACTORS[i % 7] * (HOLIDAY_FACTOR if i in holidays else 1.0)
            for i in range(n_days)
        ],
        dtype=float,
    )
    normalizer = raw.mean()
    daily = base * raw / normalizer
    decomposition = stl_decompose(daily, period=7)

    weekday_idx = [i for i in range(n_days) if i % 7 < 5 and i not in holidays]
    weekend_idx = [i for i in range(n_days) if i % 7 >= 5 and i not in holidays]
    holiday_idx = sorted(holidays)

    weekday_orders = float(daily[weekday_idx].mean()) if weekday_idx else base
    weekend_orders = float(daily[weekend_idx].mean()) if weekend_idx else base
    holiday_orders = float(daily[holiday_idx].mean()) if holiday_idx else base

    day_profile = [base * DAY_OF_WEEK_FACTORS[d] / normalizer for d in range(7)]

    return {
        "period": 7,
        "weekday_orders": round(weekday_orders, 2),
        "weekend_orders": round(weekend_orders, 2),
        "holiday_orders": round(holiday_orders, 2),
        "day_of_week_profile": _round_list(day_profile),
        "daily_series": _round_list(daily),
        "trend": _round_list(decomposition["trend"]),
        "seasonal": _round_list(decomposition["seasonal"]),
        "residual": _round_list(decomposition["residual"]),
    }
