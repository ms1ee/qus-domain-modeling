"""STL-style time-series decomposition for weekday / weekend / holiday fluctuation."""

from __future__ import annotations

import math
import random
from typing import Dict, Tuple

import pandas as pd

ANALYSIS_START = "2024-01-01"
ANALYSIS_DAYS = 365
RANDOM_SEED = 42
PUBLIC_HOLIDAYS = frozenset({"01-01", "05-01", "05-02", "05-03", "10-01", "10-02", "10-03", "12-25"})
PERIOD_TYPES = ("weekday", "weekend", "holiday")


def _analysis_index() -> pd.DatetimeIndex:
    return pd.date_range(ANALYSIS_START, periods=ANALYSIS_DAYS, freq="D")


def _circle_profile(business_circle_type: str) -> Tuple[float, float, float]:
    """Return (weekday, weekend, holiday) demand multipliers for a district type."""
    text = (business_circle_type or "").lower()
    if any(k in text for k in ("office", "business", "cbd")):
        return 1.15, 0.80, 0.70
    if any(k in text for k in ("tourist", "scenic", "entertainment")):
        return 0.90, 1.25, 1.45
    if any(k in text for k in ("campus", "school", "university")):
        return 1.05, 0.85, 0.75
    if any(k in text for k in ("residential", "community")):
        return 0.95, 1.15, 1.05
    return 1.0, 1.1, 1.2


def _holiday_mask(index: pd.DatetimeIndex) -> pd.Series:
    keys = pd.Series(index.strftime("%m-%d"), index=index)
    return keys.isin(sorted(PUBLIC_HOLIDAYS))


def generate_daily_series(base_daily_orders: float, business_circle_type: str) -> pd.Series:
    """Generate a deterministic synthetic year of daily order volumes."""
    weekday_m, weekend_m, holiday_m = _circle_profile(business_circle_type)
    holiday = _holiday_mask(_analysis_index())
    rng = random.Random(RANDOM_SEED)
    values = []
    dates = _analysis_index()
    for i, day in enumerate(dates):
        if bool(holiday.iloc[i]):
            multiplier = holiday_m
        elif day.dayofweek >= 5:
            multiplier = weekend_m
        else:
            multiplier = weekday_m
        annual = 1.0 + 0.05 * math.sin(2 * math.pi * i / ANALYSIS_DAYS)
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(base_daily_orders * multiplier * annual * noise)
    return pd.Series(values, index=dates, name="daily_orders")


def stl_like_decompose(series: pd.Series, period: int = 7, iterations: int = 2) -> pd.DataFrame:
    """Decompose a daily series into trend, weekly seasonal and remainder components.

    Uses an iterative STL-style scheme: a centred moving-average trend, a
    cycle-subseries (day-of-week) seasonal estimate, and repeated refinement.
    """
    dow = pd.Series(series.index.dayofweek, index=series.index)
    seasonal = pd.Series(1.0, index=series.index)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    for _ in range(iterations):
        deseasonal = series / seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        ratio = series / trend
        profile = ratio.groupby(dow).mean()
        seasonal = dow.map(profile).astype(float)
        seasonal = seasonal / float(seasonal.mean())
    remainder = series / (trend * seasonal)
    return pd.DataFrame(
        {
            "observed": series,
            "trend": trend,
            "seasonal": seasonal,
            "remainder": remainder,
        }
    )


def decompose_order_fluctuation(base_daily_orders: float, business_circle_type: str) -> Tuple[Dict[str, float], pd.Series]:
    """Build order fluctuation curves for weekday, weekend and holiday periods.

    Returns ``(period_daily_orders, daily_curve)`` where ``period_daily_orders``
    maps each period type to its average daily orders and ``daily_curve`` is the
    fitted daily order series (mean equal to ``base_daily_orders``).
    """
    if base_daily_orders <= 0:
        zero_curve = pd.Series(0.0, index=_analysis_index(), name="daily_orders")
        return {period: 0.0 for period in PERIOD_TYPES}, zero_curve

    series = generate_daily_series(base_daily_orders, business_circle_type)
    decomposition = stl_like_decompose(series)
    holiday = _holiday_mask(series.index)

    fitted = decomposition["trend"] * decomposition["seasonal"]
    holiday_effect = float((series / fitted)[holiday].mean())
    fitted = fitted.mask(holiday, fitted * holiday_effect)

    curve = fitted / float(fitted.mean()) * float(base_daily_orders)
    curve.name = "daily_orders"

    dow = pd.Series(series.index.dayofweek, index=series.index)
    weekend = (dow >= 5) & ~holiday
    weekday = (dow < 5) & ~holiday
    periods = {
        "weekday": float(curve[weekday].mean()),
        "weekend": float(curve[weekend].mean()),
        "holiday": float(curve[holiday].mean()),
    }
    return periods, curve
