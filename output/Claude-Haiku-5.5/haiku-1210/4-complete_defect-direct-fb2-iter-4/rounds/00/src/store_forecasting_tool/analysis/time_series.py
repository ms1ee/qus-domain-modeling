"""STL-style time series decomposition and weekly fluctuation curves.

The decomposition follows the STL principle (trend + seasonal + remainder),
implemented with pandas only: a centred moving-average trend, a robust
(median-based) seasonal component per cycle position, and the remainder.
The reference history encodes the typical chain-restaurant weekly shape
and holiday uplift; it can be replaced by real POS history when available.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

PERIOD = 7
HISTORY_WEEKS = 8
HISTORY_START = "2024-01-01"  # a Monday, so position 0 is Monday
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_PATTERN = [0.94, 0.92, 0.93, 0.95, 1.05, 1.22, 1.19]
HOLIDAY_DATES = [
    "2024-01-01",
    "2024-02-10",
    "2024-02-11",
    "2024-02-12",
    "2024-02-13",
    "2024-02-14",
]
HOLIDAY_MULTIPLIER = 1.25
WEEKLY_GROWTH = 0.01


def generate_reference_history(base_orders: float = 1.0, weeks: int = HISTORY_WEEKS) -> pd.Series:
    """Build a deterministic reference daily order history."""
    dates = pd.date_range(HISTORY_START, periods=weeks * PERIOD, freq="D")
    holidays = {pd.Timestamp(day) for day in HOLIDAY_DATES}
    values = []
    for index, day in enumerate(dates):
        value = (
            base_orders
            * WEEKDAY_PATTERN[day.dayofweek]
            * (1.0 + WEEKLY_GROWTH * index / PERIOD)
        )
        if day in holidays:
            value *= HOLIDAY_MULTIPLIER
        values.append(value)
    return pd.Series(values, index=dates, name="orders")


def stl_style_decompose(series: pd.Series, period: int = PERIOD) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and remainder parts."""
    values = series.astype(float).reset_index(drop=True)
    n = len(values)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values - trend
    positions = pd.Series([i % period for i in range(n)])
    seasonal_by_position = detrended.groupby(positions).median()
    seasonal_by_position = seasonal_by_position - seasonal_by_position.mean()
    seasonal = positions.map(seasonal_by_position).astype(float)
    remainder = values - trend - seasonal
    return pd.DataFrame(
        {
            "observed": values,
            "trend": trend,
            "seasonal": seasonal,
            "remainder": remainder,
        }
    )


def build_weekly_profile(base_daily_orders: float, weeks: int = HISTORY_WEEKS) -> Dict[str, Any]:
    """Create weekday / weekend / holiday fluctuation curves around a base volume.

    Returns a dict with:
      - ``period_orders``: average daily orders for weekday, weekend and holiday
      - ``seasonal_profile``: multiplicative factor per day of week (mean 1.0)
      - ``fluctuation_curve``: list of daily entries for one representative week
    """
    base = float(base_daily_orders)
    history = generate_reference_history(1.0, weeks)
    decomposed = stl_style_decompose(history)
    level = float(decomposed["observed"].mean())
    seasonal_values = decomposed["seasonal"].iloc[:PERIOD].tolist()

    raw = [1.0 + value / level for value in seasonal_values]
    mean_raw = sum(raw) / PERIOD
    factors = [value / mean_raw for value in raw]

    weekday_avg = base * sum(factors[:5]) / 5.0
    weekend_avg = base * sum(factors[5:]) / 2.0
    curve: List[Dict[str, Any]] = []
    for index, day_name in enumerate(WEEKDAY_NAMES):
        curve.append(
            {
                "day": day_name,
                "period": "weekday" if index < 5 else "weekend",
                "orders": round(base * factors[index], 2),
            }
        )

    return {
        "period_orders": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": base * HOLIDAY_MULTIPLIER,
        },
        "seasonal_profile": {
            name: round(factor, 4) for name, factor in zip(WEEKDAY_NAMES, factors)
        },
        "fluctuation_curve": curve,
    }
