"""Simplified STL-style decomposition of daily order volumes.

The decomposition follows the STL structure (trend + seasonal + remainder):
the trend is a centred moving average over one seasonal period, and the
seasonal component is the mean detrended value for each position in the
cycle. Iterating these two steps refines the components. Robust (outlier
down-weighting) iterations of full STL are not implemented.
"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd

SEASON_LENGTH = 7
# Relative order volume by weekday, Monday through Sunday.
WEEKLY_PROFILE = (0.88, 0.90, 0.92, 0.95, 1.08, 1.28, 1.20)
HOLIDAY_MULTIPLIER = 1.25
HISTORY_WEEKS = 8
HISTORY_START = pd.Timestamp("2024-01-01")  # a Monday
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def stl_decompose(series: pd.Series, period: int = SEASON_LENGTH,
                  iterations: int = 3) -> pd.DataFrame:
    """Decompose a daily series into observed, trend, seasonal and residual parts."""
    values = pd.Series(series, dtype=float)
    n = len(values)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    positions = pd.Series([i % period for i in range(n)], index=values.index)
    seasonal = pd.Series(0.0, index=values.index)
    trend = values.copy()
    for _ in range(iterations):
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = values - trend
        cycle = detrended.groupby(positions).mean()
        cycle = cycle - cycle.mean()
        seasonal = positions.map(cycle).astype(float)

    residual = values - trend - seasonal
    return pd.DataFrame({
        "observed": values,
        "trend": trend,
        "seasonal": seasonal,
        "resid": residual,
    })


def _normalised_profile() -> List[float]:
    mean = sum(WEEKLY_PROFILE) / len(WEEKLY_PROFILE)
    return [p / mean for p in WEEKLY_PROFILE]


def decompose_period_orders(base_daily: float) -> Dict[str, object]:
    """Produce order volume fluctuation curves for weekdays, weekends and holidays.

    A synthetic multi-week history is built from the base daily order volume
    and the weekday profile, decomposed with STL-style decomposition, and the
    recovered weekday seasonal pattern is used to build the curves.
    """
    base = max(0.0, float(base_daily))
    dates = pd.date_range(HISTORY_START, periods=HISTORY_WEEKS * SEASON_LENGTH, freq="D")
    profile = _normalised_profile()
    history = pd.Series([base * profile[ts.dayofweek] for ts in dates],
                        index=dates, dtype=float)

    frame = stl_decompose(history)
    seasonal_by_dow = frame["seasonal"].groupby(frame.index.dayofweek).mean()
    level = float(frame["trend"].mean())

    weekly_curve = [round(level + float(seasonal_by_dow.loc[d]), 2) for d in range(7)]
    weekday = round(sum(weekly_curve[:5]) / 5.0, 2)
    weekend = round(sum(weekly_curve[5:]) / 2.0, 2)
    holiday = round(level * HOLIDAY_MULTIPLIER, 2)
    return {
        "days": list(WEEKDAY_NAMES),
        "weekly_curve": weekly_curve,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
    }
