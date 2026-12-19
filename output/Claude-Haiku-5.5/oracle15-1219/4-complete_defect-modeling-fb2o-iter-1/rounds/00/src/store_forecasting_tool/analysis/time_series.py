"""STL-style time series decomposition producing demand fluctuation curves."""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd

WEEK_PROFILE = (0.92, 0.95, 0.98, 1.00, 1.10, 1.28, 1.20)  # Mon..Sun relative demand
HOLIDAY_UPLIFT = 1.35
HOLIDAY_PROFILE_DAMPING = 0.5
WEEKS_OF_HISTORY = 4
DECOMPOSITION_METHOD = "STL-style (iterative seasonal-mean + centred moving average)"


def stl_decompose(series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    The trend is estimated with a centred moving average of one seasonal period,
    the seasonal component is the mean detrended value at each position in the
    cycle, and the two steps are iterated (STL-style backfitting).
    """
    if period < 2:
        raise ValueError("period must be at least 2.")
    observed = np.asarray(series, dtype=float)
    n = observed.size
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required.")

    positions = np.arange(n) % period
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(max(1, iterations)):
        deseasonalised = pd.Series(observed - seasonal)
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = observed - trend
        profile = np.array([detrended[positions == k].mean() for k in range(period)])
        profile = profile - profile.mean()
        seasonal = profile[positions]

    residual = observed - trend - seasonal
    return pd.DataFrame(
        {"observed": observed, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def _summarise(period_type: str, frame: pd.DataFrame, mask: np.ndarray) -> Dict[str, object]:
    subset = frame[mask]
    return {
        "periodType": period_type,
        "decompositionMethod": DECOMPOSITION_METHOD,
        "trendComponent": float(subset["trend"].mean()),
        "seasonalComponent": float(subset["seasonal"].mean()),
        "residualComponent": float(subset["residual"].mean()),
        "expectedDailyOrders": float(subset["observed"].mean()),
    }


def build_demand_curves(base_daily_orders: float, weeks: int = WEEKS_OF_HISTORY) -> Dict[str, Dict[str, object]]:
    """Build order volume fluctuation curves for weekday, weekend and holiday periods."""
    base = max(0.0, float(base_daily_orders))
    profile = np.array(WEEK_PROFILE, dtype=float)
    profile = profile / profile.mean()

    normal_series = np.tile(profile, weeks) * base

    holiday_profile = 1.0 + (profile - 1.0) * HOLIDAY_PROFILE_DAMPING
    holiday_profile = holiday_profile / holiday_profile.mean()
    holiday_series = np.tile(holiday_profile, weeks) * base * HOLIDAY_UPLIFT

    normal_frame = stl_decompose(normal_series)
    holiday_frame = stl_decompose(holiday_series)

    n = len(normal_frame)
    day_index = np.arange(n) % 7
    weekday_mask = day_index < 5
    weekend_mask = ~weekday_mask
    holiday_mask = np.ones(n, dtype=bool)

    return {
        "weekday": _summarise("weekday", normal_frame, weekday_mask),
        "weekend": _summarise("weekend", normal_frame, weekend_mask),
        "holiday": _summarise("holiday", holiday_frame, holiday_mask),
    }
