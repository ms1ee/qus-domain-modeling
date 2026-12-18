"""Time series decomposition (simplified STL) and order fluctuation curves."""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

WEEKDAY_PATTERN = np.array([0.93, 0.90, 0.92, 0.95, 1.08, 1.22, 1.12])  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.25
HISTORY_WEEKS = 8
HISTORY_START = "2024-01-01"  # a Monday
HOLIDAY_OFFSETS = (30, 31, 32)
DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _centered_moving_average(values: np.ndarray, window: int) -> np.ndarray:
    return pd.Series(values).rolling(window, center=True, min_periods=1).mean().to_numpy()


def stl_decompose(values, period: int = 7, iterations: int = 3) -> Dict[str, np.ndarray]:
    """Additive STL-style decomposition into trend, seasonal and residual components.

    Implements the iterative inner loop of STL: a centred moving-average trend,
    a cycle-subseries mean seasonal estimate, and repeated refinement.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(max(1, iterations)):
        deseasonalized = y - seasonal
        trend = _centered_moving_average(deseasonalized, period)
        trend = _centered_moving_average(trend, period)
        detrended = y - trend
        pattern = np.array([np.mean(detrended[p::period]) for p in range(period)])
        pattern -= pattern.mean()
        seasonal = np.array([pattern[i % period] for i in range(n)])
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "resid": residual}


def build_fluctuation_curve(base_daily_orders: float, seed: int = 2024) -> dict:
    """Build weekday / weekend / holiday order fluctuation factors.

    A synthetic eight-week daily order history is generated from the base daily
    orders (weekly pattern, holiday uplift, growth and noise). The history is
    decomposed with STL on the log scale, so seasonal and holiday effects become
    multiplicative factors whose weekly mean is 1.
    """
    base = max(float(base_daily_orders), 0.0)
    n = HISTORY_WEEKS * 7
    dates = pd.date_range(HISTORY_START, periods=n, freq="D")
    dow = np.asarray(dates.dayofweek)
    holiday_mask = np.zeros(n, dtype=bool)
    holiday_mask[list(HOLIDAY_OFFSETS)] = True

    if base <= 0:
        zero_factors = {label: 0.0 for label in DAY_LABELS}
        return {
            "base_daily_orders": 0.0,
            "weekday_factor": 0.0,
            "weekend_factor": 0.0,
            "holiday_factor": 0.0,
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "day_of_week_factors": zero_factors,
        }

    rng = np.random.default_rng(seed)
    growth = 1.0 + 0.002 * np.arange(n)
    noise = rng.normal(0.0, 0.03, n)
    history = (
        base
        * growth
        * WEEKDAY_PATTERN[dow]
        * np.where(holiday_mask, HOLIDAY_MULTIPLIER, 1.0)
        * (1.0 + noise)
    )
    log_history = np.log(np.clip(history, 1e-6, None))
    decomposition = stl_decompose(log_history, period=7)
    seasonal = decomposition["seasonal"]
    residual = decomposition["resid"]

    dow_log = np.array([seasonal[dow == d].mean() for d in range(7)])
    dow_factor = np.exp(dow_log)
    dow_factor = dow_factor / dow_factor.mean()

    holiday_factor = float(np.exp(residual[holiday_mask].mean() - residual[~holiday_mask].mean()))
    weekday = float(dow_factor[:5].mean())
    weekend = float(dow_factor[5:].mean())

    return {
        "base_daily_orders": round(base, 2),
        "weekday_factor": round(weekday, 4),
        "weekend_factor": round(weekend, 4),
        "holiday_factor": round(holiday_factor, 4),
        "weekday_orders": round(base * weekday, 2),
        "weekend_orders": round(base * weekend, 2),
        "holiday_orders": round(base * holiday_factor, 2),
        "day_of_week_factors": {DAY_LABELS[i]: round(float(dow_factor[i]), 4) for i in range(7)},
    }
