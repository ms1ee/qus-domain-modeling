"""STL-style seasonal decomposition and order fluctuation curves.

The decomposition follows the STL structure (inner loop of cycle-subseries
smoothing, low-pass filtering and trend smoothing). It is implemented with
pandas/numpy only. The reference history used to derive weekday, weekend and
holiday fluctuation is a deterministic weekly pattern with holiday uplifts.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PERIOD = 7
REFERENCE_WEEKS = 8
REFERENCE_DOW_PATTERN = (0.88, 0.90, 0.92, 0.95, 1.08, 1.28, 1.20)
REFERENCE_HOLIDAY_UPLIFT = 1.35
REFERENCE_HOLIDAY_DAYS = (14, 15, 42)
HOLIDAY_FACTOR_BOUNDS = (1.0, 2.5)


def _odd(n: int) -> int:
    n = int(n)
    return n if n % 2 == 1 else n + 1


def decompose_stl(
    values,
    period: int = PERIOD,
    trend_window: int | None = None,
    inner_iterations: int = 2,
    seasonal_window: int = 3,
) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    y = pd.Series(np.asarray(values, dtype=float))
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")
    if trend_window is None:
        trend_window = _odd(2 * period + 1)

    trend = pd.Series(np.zeros(n))
    seasonal = pd.Series(np.zeros(n))
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = pd.Series(np.zeros(n))
        for offset in range(period):
            subseries = detrended.iloc[offset::period]
            smoothed = subseries.rolling(seasonal_window, center=True, min_periods=1).mean()
            cycle.iloc[offset::period] = smoothed.to_numpy()
        low = cycle.rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(3, center=True, min_periods=1).mean()
        seasonal = cycle - low
        deseasonal = y - seasonal
        trend = deseasonal.rolling(trend_window, center=True, min_periods=1).mean()

    residual = y - trend - seasonal
    return pd.DataFrame(
        {"observed": y, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def _reference_series(weeks: int):
    n = weeks * PERIOD
    index = np.arange(n)
    holiday_mask = np.isin(index, REFERENCE_HOLIDAY_DAYS)
    pattern = np.asarray(REFERENCE_DOW_PATTERN)[index % PERIOD]
    values = pattern * np.where(holiday_mask, REFERENCE_HOLIDAY_UPLIFT, 1.0)
    return values, holiday_mask


@lru_cache(maxsize=8)
def _reference_factors(weeks: int) -> tuple[tuple[float, ...], float]:
    """Return (day-of-week factors normalised to mean 1, holiday factor)."""
    values, holiday_mask = _reference_series(weeks)
    stl = decompose_stl(values)
    expected = (stl["trend"] + stl["seasonal"]).to_numpy()
    day_index = np.arange(len(values)) % PERIOD
    normal = ~holiday_mask
    overall = expected[normal].mean()
    day_factors = tuple(
        float(expected[normal & (day_index == d)].mean() / overall) for d in range(PERIOD)
    )
    if holiday_mask.any():
        ratio = float(np.mean(values[holiday_mask] / expected[holiday_mask]))
        holiday_factor = float(np.clip(ratio, *HOLIDAY_FACTOR_BOUNDS))
    else:
        holiday_factor = REFERENCE_HOLIDAY_UPLIFT
    return day_factors, holiday_factor


def compute_fluctuation_curves(base_orders: float, weeks: int = REFERENCE_WEEKS) -> dict:
    """Generate weekday, weekend and holiday order fluctuation curves.

    base_orders is the average daily order volume. Returned order values are
    scaled by the STL-derived factors for each period type.
    """
    base = max(0.0, float(base_orders))
    day_factors, holiday_factor = _reference_factors(weeks)
    weekday_factor = float(np.mean(day_factors[:5]))
    weekend_factor = float(np.mean(day_factors[5:]))
    return {
        "weekly_orders": {name: base * f for name, f in zip(DAY_NAMES, day_factors)},
        "day_factors": {name: f for name, f in zip(DAY_NAMES, day_factors)},
        "weekday_factor": weekday_factor,
        "weekend_factor": weekend_factor,
        "holiday_factor": holiday_factor,
        "weekday_orders": base * weekday_factor,
        "weekend_orders": base * weekend_factor,
        "holiday_orders": base * holiday_factor,
    }
