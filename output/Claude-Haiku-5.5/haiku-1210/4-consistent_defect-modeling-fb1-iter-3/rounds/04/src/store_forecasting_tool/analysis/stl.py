"""Simplified STL-style time series decomposition for order volume curves.

The decomposition iteratively separates a series into a trend (double centered moving
average), a periodic seasonal component (phase means of the detrended series) and a
residual. It is applied to a synthetic eight-week daily order series built from the
forecast base volume and weekday / holiday patterns.
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

DECOMPOSITION_METHOD = "STL (simplified: iterative moving-average trend and phase-mean seasonal)"
WEEK_PERIOD = 7
SYNTHETIC_WEEKS = 8
# Relative weekday shape, Monday through Sunday
WEEKDAY_SHAPE = np.array([0.90, 0.92, 0.95, 0.98, 1.12, 1.25, 1.18])
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_DAYS_PER_CYCLE = 3


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    return pd.Series(values).rolling(window=window, center=True, min_periods=1).mean().to_numpy()


def stl_decompose(values, period: int = WEEK_PERIOD, inner_iterations: int = 3) -> Dict[str, np.ndarray]:
    """Decompose a series into trend, seasonal, and residual components."""
    series = np.asarray(values, dtype=float)
    count = series.size
    if period < 2 or count < 2 * period:
        raise ValueError("Series is too short for the requested period.")

    positions = np.arange(count) % period
    trend = _moving_average(series, period)
    seasonal = np.zeros(count)
    phase = np.zeros(period)
    for _ in range(inner_iterations):
        detrended = series - trend
        phase = np.array([detrended[positions == p].mean() for p in range(period)])
        phase = phase - phase.mean()
        seasonal = phase[positions]
        trend = _moving_average(series - seasonal, period)
        trend = _moving_average(trend, period)
    residual = series - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "phase": phase, "residual": residual}


def _synthetic_series(base_orders: float, weeks: int):
    days = np.arange(weeks * 7)
    weekday = days % WEEK_PERIOD
    holiday = (days % HOLIDAY_CYCLE_DAYS) < HOLIDAY_DAYS_PER_CYCLE
    values = base_orders * WEEKDAY_SHAPE[weekday] * np.where(holiday, HOLIDAY_MULTIPLIER, 1.0)
    return values, holiday


def build_order_volume_curves(base_orders: float) -> Dict[str, List[float]]:
    """Build daily order volume curves for weekday, weekend and holiday periods.

    Returns a dict with keys ``weekday`` (Mon-Fri values), ``weekend`` (Sat, Sun) and
    ``holiday`` (one value per weekday Mon-Sun, scaled by the estimated holiday uplift).
    """
    if base_orders <= 0:
        return {"weekday": [0.0] * 5, "weekend": [0.0] * 2, "holiday": [0.0] * 7}

    values, holiday = _synthetic_series(base_orders, SYNTHETIC_WEEKS)
    result = stl_decompose(values, WEEK_PERIOD)
    fitted = result["trend"] + result["seasonal"]
    level = float(np.mean(result["trend"]))
    phase = result["phase"]

    holiday_ratio = 1.0
    valid = holiday & (fitted > 0)
    if np.any(valid):
        holiday_ratio = float(np.mean(values[valid] / fitted[valid]))
    holiday_ratio = max(1.0, holiday_ratio)

    weekday = [round(level + float(phase[d]), 2) for d in range(5)]
    weekend = [round(level + float(phase[d]), 2) for d in (5, 6)]
    holiday_curve = [round((level + float(phase[d])) * holiday_ratio, 2) for d in range(7)]
    return {"weekday": weekday, "weekend": weekend, "holiday": holiday_curve}
