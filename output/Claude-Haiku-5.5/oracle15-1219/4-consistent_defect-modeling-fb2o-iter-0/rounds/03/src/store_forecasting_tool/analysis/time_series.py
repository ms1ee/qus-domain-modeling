"""STL-style time series decomposition and day-type fluctuation curves."""

from __future__ import annotations

import numpy as np
import pandas as pd

DECOMPOSITION_METHOD = "STL"
WEEKDAY_PROFILE = (0.88, 0.86, 0.90, 0.95, 1.10, 1.25, 1.16)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_WEEK_CYCLE = 4
HOLIDAY_DAYS_PER_CYCLE = 3  # Mon-Wed of the first week in each cycle


def stl_decompose(values, period: int = 7, inner_iterations: int = 2) -> dict[str, np.ndarray]:
    """Additive STL-style decomposition (trend, seasonal, remainder).

    The trend is a centered moving average of one period; the seasonal component is the
    mean detrended value at each position in the cycle, refined over inner iterations.
    """
    series = np.asarray(values, dtype=float)
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    positions = np.arange(n) % period
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(inner_iterations):
        deseasonalised = pd.Series(series - seasonal)
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = series - trend
        cycle_means = np.array([detrended[positions == p].mean() for p in range(period)])
        cycle_means -= cycle_means.mean()
        seasonal = cycle_means[positions]
    remainder = series - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def _curve(values: list[float]) -> dict:
    return {"values": [round(float(v), 2) for v in values], "method": DECOMPOSITION_METHOD}


def build_fluctuation_curves(base_daily_orders: float, weeks: int = 8) -> dict[str, dict]:
    """Generate order fluctuation curves for weekday, weekend and holiday periods.

    A synthetic daily series is built from the weekly profile and holiday uplift,
    decomposed with STL, and the fitted (trend + seasonal) values are averaged per day type.
    """
    total_days = weeks * 7
    holiday_flags = [
        ((i // 7) % HOLIDAY_WEEK_CYCLE == 0) and ((i % 7) < HOLIDAY_DAYS_PER_CYCLE)
        for i in range(total_days)
    ]
    series = [
        base_daily_orders * WEEKDAY_PROFILE[i % 7] * (HOLIDAY_MULTIPLIER if holiday_flags[i] else 1.0)
        for i in range(total_days)
    ]
    parts = stl_decompose(series, period=7)
    fitted = parts["trend"] + parts["seasonal"]

    weekday_values: list[float] = []
    for dow in range(5):
        idx = [i for i in range(total_days) if i % 7 == dow and not holiday_flags[i]]
        weekday_values.append(float(np.mean(fitted[idx])) if idx else 0.0)

    weekend_values: list[float] = []
    for dow in (5, 6):
        idx = [i for i in range(total_days) if i % 7 == dow and not holiday_flags[i]]
        weekend_values.append(float(np.mean(fitted[idx])) if idx else 0.0)

    holiday_values: list[float] = []
    for dow in range(HOLIDAY_DAYS_PER_CYCLE):
        idx = [i for i in range(total_days) if i % 7 == dow and holiday_flags[i]]
        holiday_values.append(float(np.mean(fitted[idx])) if idx else 0.0)

    return {
        "weekday": _curve(weekday_values),
        "weekend": _curve(weekend_values),
        "holiday": _curve(holiday_values),
    }
