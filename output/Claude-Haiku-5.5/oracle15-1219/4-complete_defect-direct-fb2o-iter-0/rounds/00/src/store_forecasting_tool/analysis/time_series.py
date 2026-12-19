"""Time series decomposition (simplified STL) for weekday/weekend/holiday fluctuation curves."""

from __future__ import annotations

from typing import Dict, List

import pandas as pd

from .config import get_settings

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
RAW_WEEKLY_PATTERN = (0.92, 0.94, 0.96, 0.98, 1.12, 1.30, 1.18)
HISTORY_WEEKS = 8
SEASONAL_PERIOD = 7
DAILY_TREND_GROWTH = 0.002


def build_synthetic_history(weeks: int = HISTORY_WEEKS) -> pd.Series:
    """Build a deterministic daily order index history starting on a Monday."""
    n = weeks * SEASONAL_PERIOD
    index = pd.date_range("2024-01-01", periods=n, freq="D")
    values = [
        RAW_WEEKLY_PATTERN[i % SEASONAL_PERIOD] * (1.0 + DAILY_TREND_GROWTH * i)
        for i in range(n)
    ]
    return pd.Series(values, index=index, name="order_index")


def stl_like_decompose(series: pd.Series, period: int = SEASONAL_PERIOD) -> pd.DataFrame:
    """Multiplicative STL-style decomposition.

    The trend is a centred moving average of length ``period`` (the LOESS smoother
    of classic STL is replaced by this simpler smoother, since only pandas is used).
    The seasonal component is the mean detrended ratio per phase, normalised to
    average 1. The residual is what remains.

    Returns:
        DataFrame with columns observed, trend, seasonal, residual.
    """
    if len(series) < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    trend = series.rolling(window=period, center=True, min_periods=period).mean()
    trend = trend.interpolate(limit_direction="both")

    ratio = series / trend
    positions = [i % period for i in range(len(series))]
    seasonal_raw = ratio.groupby(positions).mean()
    seasonal_raw = seasonal_raw / seasonal_raw.mean()
    seasonal = pd.Series(
        [float(seasonal_raw.loc[p]) for p in positions], index=series.index, name="seasonal"
    )
    residual = series / (trend * seasonal)

    return pd.DataFrame(
        {
            "observed": series,
            "trend": trend,
            "seasonal": seasonal,
            "residual": residual,
        }
    )


def weekly_seasonal_profile() -> List[float]:
    """Return the 7-day (Mon..Sun) multiplicative profile averaging 1.0."""
    history = build_synthetic_history()
    parts = stl_like_decompose(history)
    positions = [i % SEASONAL_PERIOD for i in range(len(history))]
    profile = parts["seasonal"].groupby(positions).mean()
    return [float(profile.loc[d]) for d in range(SEASONAL_PERIOD)]


def fluctuation_curves(base_daily_orders: float) -> Dict[str, object]:
    """Generate order volume fluctuation curves for weekdays, weekends and holidays.

    Args:
        base_daily_orders: average daily order volume.

    Returns:
        dict with keys weekly_order_curve (day name -> orders), weekday_orders,
        weekend_orders and holiday_orders.
    """
    settings = get_settings()
    profile = weekly_seasonal_profile()
    weekly = {DAY_NAMES[i]: base_daily_orders * profile[i] for i in range(SEASONAL_PERIOD)}
    weekday_factor = sum(profile[:5]) / 5.0
    weekend_factor = sum(profile[5:]) / 2.0
    return {
        "weekly_order_curve": weekly,
        "weekday_orders": base_daily_orders * weekday_factor,
        "weekend_orders": base_daily_orders * weekend_factor,
        "holiday_orders": base_daily_orders * settings.holiday_multiplier,
    }
