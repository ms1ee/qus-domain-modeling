"""STL-style time series decomposition used to build weekday/weekend/holiday curves.

The decomposition follows the STL idea (trend + seasonal + remainder, iteratively
refined) but uses centred moving averages for the trend and cycle-subseries means
for the seasonal component, so only pandas/numpy are required.
"""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HISTORY_START = "2024-01-01"
HISTORY_WEEKS = 8
HOLIDAY_DATES = pd.DatetimeIndex(["2024-01-01", "2024-02-10", "2024-02-11", "2024-02-12"])
WEEKDAY_SEASONALITY = (1.00, 1.00, 1.02, 1.05, 1.12, 1.25, 1.20)  # Mon..Sun prior
HOLIDAY_UPLIFT = 1.30
NOISE_STD = 0.03
RANDOM_SEED = 2024


def generate_order_history(
    base_level: float,
    weeks: int = HISTORY_WEEKS,
    seed: int = RANDOM_SEED,
) -> pd.Series:
    """Build a synthetic daily order history from the weekly prior and holiday uplift."""
    dates = pd.date_range(HISTORY_START, periods=weeks * 7, freq="D")
    rng = np.random.default_rng(seed)
    seasonal = np.array(WEEKDAY_SEASONALITY)[dates.dayofweek.to_numpy()]
    holiday = np.where(np.asarray(dates.isin(HOLIDAY_DATES)), HOLIDAY_UPLIFT, 1.0)
    noise = 1.0 + rng.normal(0.0, NOISE_STD, len(dates))
    values = np.clip(base_level * seasonal * holiday * noise, 0.0, None)
    return pd.Series(values, index=dates, name="orders")


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a daily series into trend, seasonal and remainder components."""
    values = series.astype(float)
    positions = values.index.dayofweek.to_numpy() % period
    seasonal = pd.Series(0.0, index=values.index)
    trend = values.copy()
    for _ in range(iterations):
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = values - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series(cycle_means.reindex(positions).to_numpy(), index=values.index)
    remainder = values - trend - seasonal
    return pd.DataFrame(
        {
            "observed": values,
            "trend": trend,
            "seasonal": seasonal,
            "remainder": remainder,
        }
    )


def build_weekly_profile(base_orders: float) -> Dict[str, object]:
    """Create weekday/weekend/holiday order volume curves whose weekly mean equals base_orders."""
    base = max(float(base_orders), 0.0)
    history = generate_order_history(1.0)
    decomposition = stl_decompose(history)
    overall = float(history.mean())

    dow = history.index.dayofweek.to_numpy()
    seasonal_by_day = decomposition.groupby(dow)["seasonal"].mean()
    raw = np.array(
        [1.0 + float(seasonal_by_day.get(day, 0.0)) / overall for day in range(7)]
    )
    normalised = raw / raw.mean()
    curve = base * normalised

    holiday_mask = np.asarray(history.index.isin(HOLIDAY_DATES))
    if holiday_mask.any() and overall > 0:
        holiday_multiplier = float(history[holiday_mask].mean()) / overall
    else:
        holiday_multiplier = 1.0

    return {
        "daily_curve": {DAY_LABELS[i]: float(curve[i]) for i in range(7)},
        "weekday": float(curve[:5].mean()),
        "weekend": float(curve[5:].mean()),
        "holiday": float(base * holiday_multiplier),
        "holiday_multiplier": float(holiday_multiplier),
        "decomposition_method": "STL-style (moving-average trend, cycle-subseries seasonal)",
    }
