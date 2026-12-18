"""Order volume time-series utilities.

Implements an STL-style (Seasonal-Trend decomposition) procedure using only pandas:
the trend is estimated with a centred moving average and the seasonal component with
cycle-subseries (day-of-week) means, iterated a few times. A deterministic synthetic
history of recent weeks is used as the reference series.
"""
from __future__ import annotations

import random

import pandas as pd

WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOLIDAY_UPLIFT = 1.25
_REFERENCE_PROFILE = [0.92, 0.95, 0.98, 1.00, 1.12, 1.30, 1.22]


def generate_synthetic_history(weeks: int = 8, seed: int = 2024) -> pd.Series:
    """Create a deterministic daily order history with weekly seasonality, slight growth and noise."""
    rng = random.Random(seed)
    periods = weeks * 7
    values = []
    for i in range(periods):
        trend = 1.0 + 0.004 * i
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(100.0 * trend * _REFERENCE_PROFILE[i % 7] * noise)
    index = pd.date_range("2024-01-01", periods=periods, freq="D")
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a daily series into trend, seasonal and residual components (STL-style)."""
    values = series.astype(float)
    dow = pd.Series(values.index.dayofweek, index=values.index)
    trend = values.rolling(period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=values.index)

    for _ in range(iterations):
        detrended = values - trend
        cycle = detrended.groupby(dow).mean()
        cycle = cycle - cycle.mean()
        seasonal = dow.map(cycle).astype(float)
        deseasonalized = values - seasonal
        trend = deseasonalized.rolling(period, center=True, min_periods=1).mean()

    residual = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def weekly_fluctuation_curve(base_daily_orders: float, weeks: int = 8, seed: int = 2024) -> dict:
    """Build order volume fluctuation curves for weekdays, weekends and holidays.

    The returned average over the week equals ``base_daily_orders``.
    Returns a dict with keys: ``labels``, ``curve`` (7 values, Mon..Sun), ``weekday``
    (average Mon-Fri), ``weekend`` (average Sat-Sun), ``holiday`` (holiday-day volume).
    """
    base = max(float(base_daily_orders), 0.0)
    history = generate_synthetic_history(weeks=weeks, seed=seed)
    parts = stl_decompose(history)
    seasonal_by_dow = parts["seasonal"].groupby(parts.index.dayofweek).mean()
    level = float(history.mean())

    raw = [max(level + float(seasonal_by_dow.get(d, 0.0)), 1e-6) for d in range(7)]
    mean_raw = sum(raw) / 7.0
    factors = [value / mean_raw for value in raw]

    curve = [base * f for f in factors]
    weekday = sum(curve[:5]) / 5.0
    weekend = sum(curve[5:]) / 2.0
    holiday = base * (sum(factors[5:]) / 2.0) * HOLIDAY_UPLIFT
    return {
        "labels": list(WEEKDAY_LABELS),
        "curve": curve,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
    }
