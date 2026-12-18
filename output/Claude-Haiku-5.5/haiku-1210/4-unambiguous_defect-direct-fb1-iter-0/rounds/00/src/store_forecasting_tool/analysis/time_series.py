"""STL-style time series decomposition for order volume fluctuation.

Generates a simulated daily order history (8 weeks) around the predicted
average order volume, decomposes it into trend, weekly seasonal and residual
components, and derives fluctuation factors for weekdays, weekends and holidays.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

import pandas as pd

PERIODS: tuple[str, ...] = ("weekday", "weekend", "holiday")
WEEKDAY_PATTERN: tuple[float, ...] = (0.92, 0.90, 0.93, 0.95, 1.05, 1.25, 1.20)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.35
DEFAULT_START = date(2024, 1, 1)
SIMULATION_WEEKS = 8
SEASONAL_PERIOD = 7
HOLIDAY_DATES = frozenset(
    {
        date(2024, 1, 1),
        date(2024, 2, 10),
        date(2024, 2, 11),
        date(2024, 2, 12),
        date(2024, 2, 13),
        date(2024, 2, 14),
    }
)


def classify_day(day: date) -> str:
    """Classify a calendar day as 'holiday', 'weekend' or 'weekday'."""
    if day in HOLIDAY_DATES:
        return "holiday"
    return "weekend" if day.weekday() >= 5 else "weekday"


def build_synthetic_series(
    base_orders: float,
    start: date = DEFAULT_START,
    weeks: int = SIMULATION_WEEKS,
    seed: int = 2024,
) -> pd.Series:
    """Build a deterministic daily order series around base_orders."""
    rng = random.Random(seed)
    mean_pattern = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)
    days = [start + timedelta(days=i) for i in range(weeks * 7)]
    values: list[float] = []
    for day in days:
        factor = WEEKDAY_PATTERN[day.weekday()] / mean_pattern
        if classify_day(day) == "holiday":
            factor *= HOLIDAY_MULTIPLIER
        noise = 1.0 + rng.uniform(-0.05, 0.05)
        values.append(base_orders * factor * noise)
    return pd.Series(values, index=pd.DatetimeIndex(days), name="daily_orders")


def stl_decompose(series: pd.Series, period: int = SEASONAL_PERIOD, iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    Uses an iterative STL-style procedure: a centered moving average estimates
    the trend, cycle-subseries means estimate the seasonal component, and the
    process is repeated on the de-seasonalized series.
    """
    values = series.astype(float)
    positions = pd.Series([i % period for i in range(len(values))], index=values.index)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(iterations):
        detrended = values - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series([float(cycle_means.loc[p]) for p in positions], index=values.index)
        deseasonalized = values - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_fluctuation_profile(base_orders: float) -> dict:
    """Return fluctuation factors and order volumes for each time period.

    Keys:
        period_factors: {"weekday", "weekend", "holiday"} -> multiplier vs. average
        weekly_curve: list of 7 multipliers (Mon..Sun)
        period_orders: {"weekday", "weekend", "holiday"} -> expected daily orders
    """
    if not math.isfinite(base_orders) or base_orders <= 0:
        return {
            "period_factors": {p: 1.0 for p in PERIODS},
            "weekly_curve": [1.0] * SEASONAL_PERIOD,
            "period_orders": {p: 0.0 for p in PERIODS},
        }

    series = build_synthetic_series(base_orders)
    decomposed = stl_decompose(series)
    reconstructed = decomposed["trend"] + decomposed["seasonal"]
    overall = float(reconstructed.mean())
    if overall <= 0:
        return {
            "period_factors": {p: 1.0 for p in PERIODS},
            "weekly_curve": [1.0] * SEASONAL_PERIOD,
            "period_orders": {p: round(base_orders, 2) for p in PERIODS},
        }

    labels = [classify_day(ts.date()) for ts in reconstructed.index]
    period_factors: dict[str, float] = {}
    for period in PERIODS:
        mask = [label == period for label in labels]
        subset = reconstructed[mask]
        factor = float(subset.mean()) / overall if len(subset) else 1.0
        period_factors[period] = round(factor, 4)

    weekday_labels = pd.Series([ts.weekday() for ts in reconstructed.index], index=reconstructed.index)
    weekly_means = reconstructed.groupby(weekday_labels).mean() / overall
    weekly_curve = [
        round(float(weekly_means.loc[i]), 4) if i in weekly_means.index else 1.0
        for i in range(SEASONAL_PERIOD)
    ]

    period_orders = {p: round(base_orders * period_factors[p], 2) for p in PERIODS}
    return {
        "period_factors": period_factors,
        "weekly_curve": weekly_curve,
        "period_orders": period_orders,
    }
