"""Simplified STL decomposition and synthetic order-history generation.

STL here follows the classic inner loop: cycle-subseries smoothing for the
seasonal component, a low-pass moving average on the seasonal series, and a
centred moving average for the trend. The history used for the fluctuation
curves is generated from a weekday/weekend profile with holiday uplift and
small deterministic noise, so results are reproducible.
"""

from __future__ import annotations

import random

import pandas as pd

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_PROFILE = [0.92, 0.90, 0.93, 0.96, 1.10, 1.25, 1.22]
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_INDICES = frozenset(range(13, 16)) | frozenset(range(41, 44))


def stl_decompose(values, period: int = 7, iterations: int = 3,
                  seasonal_window: int = 7) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and remainder components."""
    y = pd.Series([float(v) for v in values], dtype=float)
    if period < 2 or len(y) < 2 * period:
        raise ValueError("STL decomposition needs at least two full periods of data.")

    trend = pd.Series(0.0, index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(iterations):
        detrended = y - trend
        cycle = pd.Series(0.0, index=y.index)
        for k in range(period):
            sub = detrended.iloc[k::period]
            win = max(1, min(seasonal_window, len(sub)))
            smoothed = sub.rolling(window=win, center=True, min_periods=1).mean()
            cycle.iloc[k::period] = smoothed.to_numpy()
        low_pass = cycle.rolling(window=period, center=True, min_periods=1).mean()
        seasonal = cycle - low_pass
        trend = (y - seasonal).rolling(window=period, center=True, min_periods=1).mean()

    remainder = y - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "remainder": remainder.tolist(),
    }


def build_order_history(base_orders: float, weeks: int = 8,
                        seed: int = 2024) -> tuple[list[float], set[int]]:
    """Generate a deterministic daily order history around ``base_orders``."""
    rng = random.Random(seed)
    values: list[float] = []
    for i in range(weeks * 7):
        mult = WEEKDAY_PROFILE[i % 7]
        if i in HOLIDAY_INDICES:
            mult *= HOLIDAY_MULTIPLIER
        noise = 1.0 + rng.gauss(0.0, 0.03)
        values.append(max(0.0, base_orders * mult * noise))
    return values, set(HOLIDAY_INDICES)
