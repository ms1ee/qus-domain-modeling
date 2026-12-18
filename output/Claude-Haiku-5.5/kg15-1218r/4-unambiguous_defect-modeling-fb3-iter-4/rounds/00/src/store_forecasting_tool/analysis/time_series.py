"""STL-style time series decomposition for order volume fluctuation curves."""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

import pandas as pd

SEASON_PERIOD = 7
# Relative weekly demand pattern, Monday..Sunday (before normalisation).
WEEKLY_PATTERN = (0.88, 0.90, 0.92, 0.96, 1.10, 1.30, 1.25)
# Indexes (0-based day offsets) of holiday days within the synthetic window.
HOLIDAY_DAY_INDEXES = (14, 15, 16, 42, 43, 44)
SYNTHETIC_WEEKS = 8
DECOMPOSITION_METHOD = "STL-style additive decomposition (seasonal period = 7 days)"


def stl_decompose(series: Sequence[float] | pd.Series, period: int = SEASON_PERIOD) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and remainder components.

    The trend is a centred moving average, the seasonal component is the mean
    detrended value at each cycle position (re-centred to zero mean), and the
    remainder is what is left over.
    """
    values = pd.Series(series, dtype=float)
    n = len(values)
    if n < 2 * period:
        raise ValueError("at least two full seasonal cycles are required for decomposition")
    trend = values.rolling(period, center=True).mean()
    if period % 2 == 0:
        trend = trend.rolling(2, center=True).mean()
    trend = trend.interpolate(limit_direction="both")
    detrended = values - trend
    positions: List[int] = [i % period for i in range(n)]
    cycle_mean = detrended.groupby(positions).mean()
    cycle_mean = cycle_mean - cycle_mean.mean()
    seasonal = pd.Series([float(cycle_mean[p]) for p in positions], index=values.index)
    remainder = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "remainder": remainder}
    )


def build_volume_fluctuation(base_daily_orders: float, holiday_multiplier: float) -> Dict[str, Any]:
    """Generate weekday / weekend / holiday fluctuation curves around the base daily volume.

    A synthetic multi-week demand series is built from the weekly pattern and holiday
    uplift, decomposed with STL-style decomposition, and the resulting weekly seasonal
    profile is normalised so that its average over a week equals 1.0.
    """
    days = pd.date_range(start=pd.Timestamp("2024-01-01"), periods=SYNTHETIC_WEEKS * 7, freq="D")
    dow = [int(d.dayofweek) for d in days]
    values = []
    for i, weekday in enumerate(dow):
        is_holiday = i in HOLIDAY_DAY_INDEXES
        factor = WEEKLY_PATTERN[weekday] * (holiday_multiplier if is_holiday else 1.0)
        values.append(float(base_daily_orders) * factor)
    series = pd.Series(values, index=days)

    decomposition = stl_decompose(series)
    trend_level = float(decomposition["trend"].mean())
    profile = decomposition["seasonal"].groupby(dow).mean()
    raw = [trend_level + float(profile[d]) for d in range(7)]
    average = sum(raw) / 7.0
    if average <= 0:
        curve = [1.0] * 7
    else:
        curve = [r / average for r in raw]

    weekday_multiplier = sum(curve[0:5]) / 5.0
    weekend_multiplier = sum(curve[5:7]) / 2.0
    base = float(base_daily_orders)
    return {
        "decomposition_method": DECOMPOSITION_METHOD,
        "weekly_curve": [round(c, 4) for c in curve],
        "weekday_multiplier": round(weekday_multiplier, 4),
        "weekend_multiplier": round(weekend_multiplier, 4),
        "holiday_multiplier": float(holiday_multiplier),
        "weekday_orders": round(base * weekday_multiplier, 2),
        "weekend_orders": round(base * weekend_multiplier, 2),
        "holiday_orders": round(base * float(holiday_multiplier), 2),
    }
