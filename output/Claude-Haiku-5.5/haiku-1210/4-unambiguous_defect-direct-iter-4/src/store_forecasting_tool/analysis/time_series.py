"""Simplified STL-style decomposition for daily order fluctuation curves."""

from __future__ import annotations

import pandas as pd

WINDOW_DAYS = 28
SEASON_PERIOD = 7
# Monday .. Sunday multiplicative weekly pattern (normalized later).
WEEKDAY_PATTERN = (0.90, 0.90, 0.92, 0.95, 1.10, 1.20, 1.13)
# Day offsets inside the 28-day window that are public holidays.
HOLIDAY_DAY_INDEXES = frozenset({10, 11, 12, 24, 25})
HOLIDAY_UPLIFT = 1.30


def day_type(index: int) -> str:
    """Classify a day offset (0 = Monday of the window) as weekday, weekend, or holiday."""
    if index in HOLIDAY_DAY_INDEXES:
        return "holiday"
    return "weekend" if index % 7 >= 5 else "weekday"


def stl_decompose(values: list[float], period: int = SEASON_PERIOD,
                  iterations: int = 3) -> tuple[list[float], list[float], list[float]]:
    """Iterative seasonal-trend decomposition (STL-style) returning trend, seasonal, residual."""
    n = len(values)
    if n == 0:
        return [], [], []
    series = pd.Series([float(v) for v in values])
    if n < period:
        zeros = [0.0] * n
        return list(series), zeros, zeros

    seasonal = pd.Series(0.0, index=series.index)
    trend = series.copy()
    for _ in range(iterations):
        deseasoned = series - seasonal
        trend = deseasoned.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        position_means = [float(detrended.iloc[i::period].mean()) for i in range(period)]
        center = sum(position_means) / period
        position_means = [m - center for m in position_means]
        seasonal = pd.Series([position_means[i % period] for i in range(n)], index=series.index)

    residual = series - trend - seasonal
    return trend.tolist(), seasonal.tolist(), residual.tolist()


def build_order_fluctuation(base_orders: float, window_days: int = WINDOW_DAYS) -> dict:
    """Build a daily order fluctuation curve whose average equals base_orders.

    Returns weekday, weekend and holiday average orders plus the per-day curve.
    """
    base = max(float(base_orders), 0.0)
    labels = [day_type(i) for i in range(window_days)]
    raw = [WEEKDAY_PATTERN[i % 7] * (HOLIDAY_UPLIFT if labels[i] == "holiday" else 1.0)
           for i in range(window_days)]
    raw_mean = sum(raw) / len(raw)
    observed = [base * r / raw_mean for r in raw]

    trend, seasonal, _ = stl_decompose(observed)
    fitted = [t + s for t, s in zip(trend, seasonal)]
    fitted_mean = sum(fitted) / len(fitted) if fitted else 0.0
    if fitted_mean > 0:
        curve = [max(f, 0.0) * base / fitted_mean for f in fitted]
    else:
        curve = [0.0] * window_days

    def _average(kind: str) -> float:
        values = [c for c, label in zip(curve, labels) if label == kind]
        return sum(values) / len(values) if values else base

    return {
        "fluctuation_labels": labels,
        "fluctuation_curve": curve,
        "weekday_orders": _average("weekday"),
        "weekend_orders": _average("weekend"),
        "holiday_orders": _average("holiday"),
    }
