"""Time-series decomposition (simplified STL) and weekly order fluctuation curves."""
from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# Relative day-of-week demand pattern used to generate the reference history.
WEEKLY_PATTERN = (-0.06, -0.04, -0.03, -0.02, 0.00, 0.22, 0.18)
HOLIDAY_UPLIFT = 1.35
HISTORY_WEEKS = 8
BASE_LEVEL = 100.0
GROWTH_PER_DAY = 0.002


def stl_decompose(values: Sequence[float], period: int = 7,
                  inner_iterations: int = 5) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    This is a simplified STL: an iterative loop that estimates the seasonal
    component from cycle-subseries means and the trend from a centered moving
    average of one full period.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    trend = pd.Series(0.0, index=series.index)
    seasonal = pd.Series(0.0, index=series.index)
    for _ in range(max(1, inner_iterations)):
        detrended = series - trend
        cycle_means = pd.Series([detrended.iloc[i::period].mean() for i in range(period)])
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series([cycle_means.iloc[i % period] for i in range(n)], index=series.index)
        deseasonalized = series - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()

    residual = series - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
    }


def build_weekly_curves(base_daily_orders: float) -> Dict:
    """Build day-of-week and period order curves around a base daily order volume.

    The reference history is decomposed with STL; the weekly seasonal profile
    yields the Mon..Sun curve (normalized so its mean equals the base volume).
    Holiday volume is the average weekday volume multiplied by the holiday uplift.
    """
    base = max(float(base_daily_orders), 0.0)

    history: List[float] = []
    for day in range(HISTORY_WEEKS * 7):
        level = BASE_LEVEL * (1.0 + GROWTH_PER_DAY * day)
        history.append(level * (1.0 + WEEKLY_PATTERN[day % 7]))

    decomposition = stl_decompose(history, period=7)
    seasonal_profile = decomposition["seasonal"][:7]
    mean_level = sum(history) / len(history)
    raw = [mean_level + s for s in seasonal_profile]
    average_raw = sum(raw) / len(raw)
    factors = [r / average_raw for r in raw]

    weekday_curve = [base * f for f in factors]
    weekday_avg = sum(weekday_curve[:5]) / 5.0
    weekend_avg = sum(weekday_curve[5:]) / 2.0
    holiday_avg = weekday_avg * HOLIDAY_UPLIFT

    return {
        "day_names": list(DAY_NAMES),
        "weekday_curve": weekday_curve,
        "period_orders": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": holiday_avg,
        },
        "seasonal_profile": seasonal_profile,
    }
