"""STL-style time series decomposition for weekday / weekend / holiday order curves."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List

import pandas as pd

# Relative demand by day of week (Mon..Sun) used to build the synthetic history
DOW_PATTERN = (0.90, 0.92, 0.95, 0.98, 1.10, 1.25, 1.20)
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HISTORY_WEEKS = 8
TREND_GROWTH = 0.004
SEASONAL_PERIOD = 7


def build_synthetic_history(weeks: int = HISTORY_WEEKS, start: str = "2024-01-01") -> pd.Series:
    """Create a deterministic relative-demand history starting on a Monday."""
    index = pd.date_range(start=start, periods=weeks * SEASONAL_PERIOD, freq="D")
    values = [DOW_PATTERN[ts.dayofweek] * (1.0 + TREND_GROWTH * i) for i, ts in enumerate(index)]
    return pd.Series(values, index=index, name="relative_orders")


def stl_decompose(values: pd.Series, period: int = SEASONAL_PERIOD, iterations: int = 3) -> pd.DataFrame:
    """Additive STL-style decomposition into trend, seasonal and residual components."""
    y = values.astype(float).reset_index(drop=True)
    n = len(y)
    seasonal = pd.Series([0.0] * n)
    trend = pd.Series([float(y.mean())] * n)
    for _ in range(iterations):
        deseasonalized = y - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=period, center=True, min_periods=1).mean()
        detrended = y - trend
        cycle_means = [float(detrended.iloc[i::period].mean()) for i in range(period)]
        mean_of_cycles = sum(cycle_means) / period
        cycle_means = [value - mean_of_cycles for value in cycle_means]
        seasonal = pd.Series([cycle_means[i % period] for i in range(n)])
    residual = y - trend - seasonal
    return pd.DataFrame({"trend": trend.values, "seasonal": seasonal.values, "resid": residual.values})


@lru_cache(maxsize=1)
def compute_weekly_factors() -> tuple:
    """Return normalized day-of-week multipliers (mean of 7 values equals 1)."""
    history = build_synthetic_history()
    decomposition = stl_decompose(history, period=SEASONAL_PERIOD)
    level = float(decomposition["trend"].mean())
    relative = 1.0 + decomposition["seasonal"] / level
    dow_values = history.index.dayofweek.to_numpy()
    grouped = relative.groupby(dow_values).mean().reindex(range(SEASONAL_PERIOD))
    grouped = grouped / grouped.mean()
    return tuple(float(v) for v in grouped.values)


def build_weekly_profile(base_daily_orders: float, holiday_multiplier: float = 1.35) -> Dict[str, Any]:
    """Build weekday, weekend and holiday daily order curves from a base daily volume."""
    factors = compute_weekly_factors()
    curve: List[float] = [base_daily_orders * f for f in factors]
    weekday = sum(curve[:5]) / 5.0
    weekend = sum(curve[5:]) / 2.0
    holiday = weekend * holiday_multiplier
    return {
        "day_labels": list(DAY_LABELS),
        "weekly_curve": curve,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
        "average": sum(curve) / len(curve),
    }
