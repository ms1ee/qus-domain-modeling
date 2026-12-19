"""Time-series decomposition (simplified STL) and demand curves."""

from __future__ import annotations

import math
from datetime import date
from typing import Union

import pandas as pd

WEEKDAY_FACTORS = {0: 0.95, 1: 0.92, 2: 0.95, 3: 1.00, 4: 1.08, 5: 1.22, 6: 1.12}
HOLIDAY_FACTOR = 1.35
# (start (month, day), end (month, day)) inclusive; simple fixed holiday calendar.
HOLIDAY_RANGES = (((1, 1), (1, 3)), ((5, 1), (5, 5)), ((10, 1), (10, 7)))
PERIOD_TYPES = ("weekday", "weekend", "holiday")


def is_holiday(day: Union[date, pd.Timestamp]) -> bool:
    md = (day.month, day.day)
    return any(start <= md <= end for start, end in HOLIDAY_RANGES)


def classify_period(day: Union[date, pd.Timestamp]) -> str:
    if is_holiday(day):
        return "holiday"
    if day.weekday() >= 5:
        return "weekend"
    return "weekday"


def stl_decompose(series: pd.Series, period: int = 7) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    This is a lightweight STL-style decomposition: the trend is a double
    centred moving average, the seasonal component is the mean detrended
    value for each position in the cycle (centred to zero mean), and the
    residual is what remains.
    """
    values = series.astype(float)
    if period < 1:
        raise ValueError("period must be >= 1")
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    trend = trend.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values - trend

    positions = pd.Series([i % period for i in range(len(values))], index=values.index)
    seasonal_means = detrended.groupby(positions).mean()
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = positions.map(seasonal_means).astype(float)
    residual = values - trend - seasonal

    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_demand_curves(
    predicted_daily_orders: float,
    start_date: str = "2025-01-01",
    days: int = 365,
) -> dict[str, dict]:
    """Build order volume curves for weekdays, weekends and holidays.

    A synthetic daily pattern (weekly seasonality, holiday uplift and a small
    deterministic fluctuation) is scaled so that its mean equals the predicted
    daily orders, then decomposed with ``stl_decompose``. Averages of the
    decomposition components are reported per period type.
    """
    dates = pd.date_range(start=start_date, periods=days, freq="D")
    period_types = [classify_period(ts) for ts in dates]

    raw = []
    for index, ts in enumerate(dates):
        if period_types[index] == "holiday":
            multiplier = HOLIDAY_FACTOR
        else:
            multiplier = WEEKDAY_FACTORS[ts.dayofweek]
        wobble = 1.0 + 0.03 * math.sin(2.0 * math.pi * index / 11.0)
        raw.append(multiplier * wobble)

    series = pd.Series(raw, index=dates, dtype=float)
    mean_value = float(series.mean())
    if mean_value > 0 and predicted_daily_orders > 0:
        series = series * (float(predicted_daily_orders) / mean_value)
    else:
        series = series * 0.0

    decomposition = stl_decompose(series, period=7)
    decomposition["period_type"] = period_types

    curves: dict[str, dict] = {}
    for period_type in PERIOD_TYPES:
        mask = decomposition["period_type"] == period_type
        count = int(mask.sum())
        if count == 0:
            continue
        subset = decomposition[mask]
        curves[period_type] = {
            "period_type": period_type,
            "days": count,
            "order_volume": float(subset["observed"].mean()),
            "trend_component": float(subset["trend"].mean()),
            "seasonal_component": float(subset["seasonal"].mean()),
            "residual_component": float(subset["residual"].mean()),
        }
    return curves
