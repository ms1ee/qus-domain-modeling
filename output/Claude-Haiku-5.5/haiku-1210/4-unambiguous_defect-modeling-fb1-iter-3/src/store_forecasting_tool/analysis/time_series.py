"""Simplified STL-style decomposition and day-type order volume curves."""

from __future__ import annotations

from typing import Dict

import pandas as pd

DAY_TYPE_MULTIPLIERS: Dict[str, float] = {"weekday": 1.0, "weekend": 1.25, "holiday": 1.5}
CALENDAR_START = "2024-01-01"
CALENDAR_DAYS = 56
HOLIDAY_DATES = ("2024-02-09", "2024-02-10", "2024-02-11", "2024-02-12")
SEASONAL_PERIOD = 7


def build_day_type_calendar(
    start: str = CALENDAR_START,
    days: int = CALENDAR_DAYS,
    holidays: tuple = HOLIDAY_DATES,
) -> pd.Series:
    """Label each day of the horizon as weekday, weekend or holiday."""
    dates = pd.date_range(start=start, periods=days, freq="D")
    holiday_set = {pd.Timestamp(h) for h in holidays}
    types = []
    for day in dates:
        if day in holiday_set:
            types.append("holiday")
        elif day.dayofweek >= 5:
            types.append("weekend")
        else:
            types.append("weekday")
    return pd.Series(types, index=dates, name="day_type")


def synthesize_history(base_daily_orders: float, calendar: pd.Series) -> pd.Series:
    """Build a deterministic daily order history whose mean equals the base volume."""
    raw = []
    for i, day_type in enumerate(calendar.tolist()):
        wiggle = 1.0 + 0.02 * (((i * 37) % 11) - 5) / 5.0
        raw.append(DAY_TYPE_MULTIPLIERS[day_type] * wiggle)
    series = pd.Series(raw, index=calendar.index, name="orders", dtype=float)
    mean = float(series.mean())
    if mean > 0:
        series = series * (base_daily_orders / mean)
    return series


def stl_decompose(series: pd.Series, period: int = SEASONAL_PERIOD, iterations: int = 2) -> Dict[str, pd.Series]:
    """Decompose a series into trend, seasonal and residual components.

    The trend uses a centred moving average. The seasonal component is obtained
    by smoothing each cycle-subseries and removing its level, iterated a few times
    (an STL-style inner loop built with pandas only).
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(values)
    if n < 2 * period:
        raise ValueError("series is too short for the requested seasonal period")

    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(iterations):
        detrended = values - trend
        cycle = pd.Series(0.0, index=values.index)
        for phase in range(period):
            positions = list(range(phase, n, period))
            sub = detrended.iloc[positions]
            smoothed = sub.rolling(window=3, center=True, min_periods=1).mean()
            cycle.iloc[positions] = smoothed.tolist()
        cycle = cycle - cycle.rolling(window=period, center=True, min_periods=1).mean()
        seasonal = cycle
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()

    residual = values - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_order_volume_curves(base_daily_orders: float, period: int = SEASONAL_PERIOD) -> dict:
    """Generate weekday, weekend and holiday order volume curves via decomposition."""
    base = max(float(base_daily_orders), 0.0)
    if base == 0:
        result = {day_type: 0.0 for day_type in DAY_TYPE_MULTIPLIERS}
        result["weekly_seasonal_profile"] = [0.0] * period
        result["trend_level"] = 0.0
        result["decomposition_method"] = "STL-style decomposition"
        result["period"] = period
        return result

    calendar = build_day_type_calendar()
    history = synthesize_history(base, calendar)
    parts = stl_decompose(history, period=period)
    reconstructed = parts["trend"] + parts["seasonal"] + parts["residual"]
    day_types = calendar.reset_index(drop=True)

    result: dict = {}
    for day_type in DAY_TYPE_MULTIPLIERS:
        mask = day_types == day_type
        value = reconstructed[mask].mean() if mask.any() else base
        result[day_type] = round(float(value), 2)
    result["weekly_seasonal_profile"] = [round(float(x), 2) for x in parts["seasonal"].iloc[:period]]
    result["trend_level"] = round(float(parts["trend"].mean()), 2)
    result["decomposition_method"] = "STL-style decomposition (moving-average trend, cycle-subseries smoothing)"
    result["period"] = period
    return result
