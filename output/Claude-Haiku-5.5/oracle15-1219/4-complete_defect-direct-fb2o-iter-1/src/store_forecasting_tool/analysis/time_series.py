"""STL-style time series decomposition and day-type fluctuation curves."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.project_models import normalize_key

DEFAULT_PERIOD = 7
HOLIDAY_PERIOD_DAYS = 28
HOLIDAY_LENGTH_DAYS = 3
HOLIDAY_MULTIPLIER = 1.35
DEFAULT_WEEKEND_MULTIPLIER = 1.15
WEEKEND_MULTIPLIER_BY_CIRCLE = {
    "tourist": 1.35,
    "core_commercial": 1.25,
    "commercial": 1.25,
    "residential": 1.20,
    "campus": 1.10,
    "transport_hub": 1.10,
    "office": 0.85,
}


def stl_decompose(
    values,
    period: int = DEFAULT_PERIOD,
    n_iter: int = 2,
    trend_window: int | None = None,
) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    Implements the STL inner loop: cycle-subseries smoothing for the seasonal
    component, a low-pass filter to keep the seasonal part zero-centred, and
    moving-average trend estimation on the deseasonalized series.

    Returns a DataFrame with columns: observed, trend, seasonal, residual.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if period < 2:
        raise ValueError("period must be at least 2.")
    if n < 2 * period:
        raise ValueError("At least two full periods of data are required.")
    if trend_window is None:
        trend_window = period if period % 2 == 1 else period + 1

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(max(1, n_iter)):
        detrended = pd.Series(y - trend)
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            smoothed = detrended.iloc[idx].rolling(window=3, center=True, min_periods=1).mean()
            cycle[idx] = smoothed.to_numpy()
        low_pass = pd.Series(cycle).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        seasonal = cycle - low_pass
        deseasonalized = pd.Series(y - seasonal)
        trend = deseasonalized.rolling(window=trend_window, center=True, min_periods=1).mean().to_numpy()

    residual = y - trend - seasonal
    return pd.DataFrame({"observed": y, "trend": trend, "seasonal": seasonal, "residual": residual})


def generate_sample_history(circle_type: str = "", days: int = 56) -> tuple[np.ndarray, np.ndarray]:
    """Create a deterministic baseline order history with weekend and holiday effects.

    Used when no real order history is supplied. Returns (values, holiday_flags).
    """
    weekend_multiplier = WEEKEND_MULTIPLIER_BY_CIRCLE.get(
        normalize_key(circle_type), DEFAULT_WEEKEND_MULTIPLIER
    )
    idx = np.arange(days)
    values = 100.0 * (1.0 + 0.03 * np.sin(idx))
    weekend = (idx % 7) >= 5
    values = np.where(weekend, values * weekend_multiplier, values)
    holiday = (idx % HOLIDAY_PERIOD_DAYS) < HOLIDAY_LENGTH_DAYS
    values = np.where(holiday, values * HOLIDAY_MULTIPLIER, values)
    return values, holiday


def _safe_mean(values: np.ndarray, fallback: float) -> float:
    return float(np.mean(values)) if values.size > 0 else fallback


def build_fluctuation_curves(
    base_daily_orders: float,
    business_circle_type: str = "",
    history=None,
    holiday_flags=None,
) -> dict:
    """Build order volume fluctuation curves for weekdays, weekends and holidays.

    The history is decomposed with STL; the ratio of observed values to the
    trend gives the day-type multipliers. Multipliers are normalized so that
    one average week reproduces ``base_daily_orders`` on average.

    Returns a dict with keys: weekday, weekend, holiday (floats, orders/day)
    and weekly_curve (list of 7 floats, Monday to Sunday).
    """
    base = max(0.0, float(base_daily_orders))
    if history is None:
        history, holiday_flags = generate_sample_history(business_circle_type)
    y = np.asarray(history, dtype=float)
    n = y.size
    holiday = np.zeros(n, dtype=bool) if holiday_flags is None else np.asarray(holiday_flags, dtype=bool)

    decomposition = stl_decompose(y)
    trend = decomposition["trend"].to_numpy()
    ratio = y / np.where(np.abs(trend) > 1e-9, trend, 1.0)

    days = np.arange(n) % 7
    weekend = days >= 5
    regular = ~holiday

    weekday_index = _safe_mean(ratio[regular & ~weekend], 1.0)
    weekend_index = _safe_mean(ratio[regular & weekend], weekday_index)
    holiday_index = _safe_mean(ratio[holiday], weekend_index)
    weekly_index = [_safe_mean(ratio[regular & (days == d)], weekday_index) for d in range(7)]

    normalizer = (5.0 * weekday_index + 2.0 * weekend_index) / 7.0
    if normalizer <= 1e-9:
        normalizer = 1.0

    return {
        "weekday": round(base * weekday_index / normalizer, 2),
        "weekend": round(base * weekend_index / normalizer, 2),
        "holiday": round(base * holiday_index / normalizer, 2),
        "weekly_curve": [round(base * value / normalizer, 2) for value in weekly_index],
    }
