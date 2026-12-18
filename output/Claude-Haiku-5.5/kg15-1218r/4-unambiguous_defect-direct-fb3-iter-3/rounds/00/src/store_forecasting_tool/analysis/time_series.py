"""STL-style time series decomposition for weekday/weekend/holiday fluctuation.

The decomposition is implemented with pandas/numpy only (no statsmodels):
a centred moving-average trend, a period-7 seasonal profile estimated from
the detrended ratios, and the remaining residual.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

WEEK_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# Relative demand by weekday (Mon..Sun) used to synthesise the history.
BASE_WEEKLY_PATTERN = (0.90, 0.92, 0.94, 0.98, 1.10, 1.22, 1.14)
SYNTHETIC_START = pd.Timestamp("2024-01-01")  # a Monday
HISTORY_WEEKS = 8


def stl_like_decompose(values, period: int = 7) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and residual parts.

    The model is multiplicative: observed = trend * seasonal * residual.
    The seasonal profile is normalised to average 1 over one period.
    """
    series = pd.Series(np.asarray(values, dtype=float))
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    safe_trend = trend.where(trend > 0, np.nan)
    ratio = series / safe_trend

    positions = np.arange(len(series)) % period
    profile = ratio.groupby(positions).mean().reindex(range(period)).fillna(1.0)
    mean_value = profile.mean()
    if mean_value > 0:
        profile = profile / mean_value
    seasonal = pd.Series(profile.reindex(positions).to_numpy(), index=series.index)

    denominator = trend * seasonal
    residual = (series / denominator.where(denominator > 0, np.nan)).fillna(0.0)

    return pd.DataFrame(
        {
            "observed": series,
            "trend": trend,
            "seasonal": seasonal,
            "residual": residual,
        }
    )


def build_weekly_fluctuation(
    base_daily_orders: float,
    holiday_multiplier: float = 1.30,
    weeks: int = HISTORY_WEEKS,
) -> Dict[str, object]:
    """Generate weekday/weekend/holiday order curves around a base daily volume.

    A synthetic multi-week history is built from the base volume, the weekly
    demand pattern and a mild growth trend; it is then decomposed to recover a
    stable weekly seasonal profile. The profile is normalised so that its
    weekly average equals the base daily orders.
    """
    base = max(0.0, float(base_daily_orders))
    index = pd.date_range(SYNTHETIC_START, periods=weeks * 7, freq="D")
    pattern = np.array(BASE_WEEKLY_PATTERN)
    growth = np.linspace(1.0, 1.02, len(index))
    history = base * pattern[index.dayofweek.to_numpy()] * growth

    decomposed = stl_like_decompose(history, period=7)
    decomposed.index = index
    profile = decomposed.groupby(decomposed.index.dayofweek)["seasonal"].mean()
    profile = profile.reindex(range(7)).fillna(1.0)
    profile_mean = profile.mean()
    if profile_mean > 0:
        profile = profile / profile_mean

    curve = {WEEK_DAYS[i]: float(base * profile.loc[i]) for i in range(7)}
    weekday_orders = float(np.mean([curve[d] for d in WEEK_DAYS[:5]]))
    weekend_orders = float(np.mean([curve[d] for d in WEEK_DAYS[5:]]))
    holiday_orders = float(base * holiday_multiplier)

    return {
        "weekly_curve": curve,
        "weekday_orders": weekday_orders,
        "weekend_orders": weekend_orders,
        "holiday_orders": holiday_orders,
        "seasonal_profile": {WEEK_DAYS[i]: float(profile.loc[i]) for i in range(7)},
    }
