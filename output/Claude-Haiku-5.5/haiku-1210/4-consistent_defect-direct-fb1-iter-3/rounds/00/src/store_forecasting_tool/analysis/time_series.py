"""Time series decomposition (simplified STL) and weekday/weekend/holiday order curves."""

from __future__ import annotations

import pandas as pd

# Relative demand by weekday (Mon..Sun) used for the reference series.
WEEKDAY_PROFILE = (0.92, 0.94, 0.96, 0.98, 1.05, 1.20, 1.15)
HOLIDAY_MULTIPLIER = 1.30
REFERENCE_WEEKS = 4


def stl_decompose(series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    This is a lightweight STL-style decomposition: the trend is a centered
    moving average, the seasonal component is the median of each cycle
    position (cycle-subseries smoothing), and the two are refined iteratively.
    """
    observed = pd.Series(list(series), dtype=float).reset_index(drop=True)
    n = len(observed)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    positions = pd.Series([i % period for i in range(n)])
    trend = observed.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=observed.index)
    for _ in range(iterations):
        detrended = observed - trend
        cycle_medians = detrended.groupby(positions).median()
        seasonal = positions.map(cycle_medians).astype(float)
        seasonal = seasonal - seasonal.mean()
        deseasonalized = observed - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = observed - trend - seasonal
    return pd.DataFrame(
        {"observed": observed, "trend": trend, "seasonal": seasonal, "resid": residual}
    )


def build_period_curves(base_orders: float) -> dict:
    """Build daily order curves for weekdays, weekends and holidays.

    The reference weekly pattern is decomposed with ``stl_decompose`` so that the
    weekday seasonal effects are estimated rather than hard-coded.
    """
    base = max(float(base_orders), 0.0)
    days = 7 * REFERENCE_WEEKS
    series = [base * WEEKDAY_PROFILE[day % 7] for day in range(days)]
    decomposition = stl_decompose(series, period=7)
    level = float(decomposition["trend"].mean())
    seasonal_by_weekday = decomposition["seasonal"].iloc[:7].tolist()
    weekly_curve = [max(level + s, 0.0) for s in seasonal_by_weekday]
    weekday_value = sum(weekly_curve[:5]) / 5.0
    weekend_value = sum(weekly_curve[5:7]) / 2.0
    holiday_value = base * HOLIDAY_MULTIPLIER
    return {
        "weekday": round(weekday_value, 2),
        "weekend": round(weekend_value, 2),
        "holiday": round(holiday_value, 2),
        "weekly_curve": [round(v, 2) for v in weekly_curve],
        "seasonal_components": [round(s, 4) for s in seasonal_by_weekday],
    }
