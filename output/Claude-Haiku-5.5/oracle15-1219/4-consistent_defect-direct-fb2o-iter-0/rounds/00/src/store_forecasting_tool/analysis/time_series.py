"""Daily order simulation and STL-style time series decomposition.

The decomposition is a self-contained implementation of the STL idea
(iterative trend smoothing plus a weekly seasonal profile) using pandas,
so no additional third-party statistics package is required.
"""

from __future__ import annotations

import datetime as dt
import random

import pandas as pd

HOLIDAY_MONTH_DAYS = {
    (1, 1), (1, 2), (1, 3),
    (5, 1), (5, 2), (5, 3),
    (10, 1), (10, 2), (10, 3), (10, 4), (10, 5), (10, 6), (10, 7),
    (12, 25),
}
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_PATTERN = (1.00, 1.00, 1.00, 1.00, 1.10, 1.25, 1.20)
HOLIDAY_UPLIFT = 1.30
NOISE_SD = 0.05
START_DATE = dt.date(2024, 1, 1)


def holiday_flags(index: pd.DatetimeIndex) -> pd.Series:
    """Boolean series marking holiday dates in the index."""
    return pd.Series([(d.month, d.day) in HOLIDAY_MONTH_DAYS for d in index], index=index)


def simulate_daily_history(base_orders: float, days: int = 364, seed: int = 0) -> pd.Series:
    """Generate a synthetic daily order history with weekly and holiday patterns.

    The series is rescaled so that its mean equals ``base_orders``.
    """
    rng = random.Random(seed)
    index = pd.date_range(start=pd.Timestamp(START_DATE), periods=days, freq="D")
    holidays = holiday_flags(index)
    values = []
    for position, day in enumerate(index):
        factor = WEEKDAY_PATTERN[day.dayofweek]
        if holidays.iloc[position]:
            factor *= HOLIDAY_UPLIFT
        noise = 1 + rng.gauss(0.0, NOISE_SD)
        values.append(max(base_orders * factor * noise, 0.0))
    series = pd.Series(values, index=index, name="orders", dtype=float)
    mean = float(series.mean())
    if mean > 0 and base_orders > 0:
        series = series * (base_orders / mean)
    return series


def stl_decompose(series: pd.Series, period: int = 7, inner_iter: int = 2) -> pd.DataFrame:
    """Decompose a daily series into trend, weekly seasonal and residual components."""
    values = series.astype(float)
    dow = pd.Series(values.index.dayofweek, index=values.index)
    seasonal = pd.Series(0.0, index=values.index)
    trend = values.copy()
    for _ in range(inner_iter):
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.bfill().ffill()
        detrended = values - trend
        profile = detrended.groupby(dow).mean()
        profile = profile - profile.mean()
        seasonal = dow.map(profile).astype(float)
    resid = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "resid": resid}
    )


def build_fluctuation_curves(history: pd.Series, decomposition: pd.DataFrame, predicted: float) -> dict:
    """Build weekday / weekend / holiday order curves scaled to the predicted daily orders.

    Returns a dict with ``day_types`` (weekday, weekend, holiday -> orders per day)
    and ``weekly_seasonal_index`` (day name -> seasonal index from decomposition).
    """
    index = history.index
    holiday = holiday_flags(index)
    weekend = pd.Series(index.dayofweek >= 5, index=index)
    weekday_mask = (~weekend) & (~holiday)
    weekend_mask = weekend & (~holiday)

    overall = float(history.mean())
    scale = predicted / overall if overall > 0 else 0.0

    def _level(mask: pd.Series, default: float) -> float:
        if bool(mask.any()):
            return float(history[mask].mean()) * scale
        return default

    day_types = {
        "weekday": _level(weekday_mask, predicted),
        "weekend": _level(weekend_mask, predicted),
        "holiday": _level(holiday, predicted * HOLIDAY_UPLIFT),
    }

    seasonal = decomposition["seasonal"]
    by_dow = seasonal.groupby(seasonal.index.dayofweek).mean()
    weekly_index = {DAY_NAMES[d]: float(by_dow.get(d, 0.0)) for d in range(7)}
    return {"day_types": day_types, "weekly_seasonal_index": weekly_index}
