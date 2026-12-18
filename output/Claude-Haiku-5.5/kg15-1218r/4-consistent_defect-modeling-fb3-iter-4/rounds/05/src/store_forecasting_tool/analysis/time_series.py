"""STL-style time series decomposition for order volume fluctuation curves.

The decomposition is implemented with pandas only: a robust, iterative
seasonal-trend decomposition (inner loop: cycle-subseries smoothing for the
seasonal component, centred moving average for the trend; outer loop: bisquare
robustness weights on residuals).
"""

from __future__ import annotations

import random
from statistics import mean
from typing import Dict, List, Sequence

import pandas as pd

WEEKLY_DEMAND_PROFILE = (0.90, 0.92, 0.95, 1.00, 1.10, 1.25, 1.18)  # Monday .. Sunday
WEEKDAY_INDEXES = (0, 1, 2, 3, 4)
WEEKEND_INDEXES = (5, 6)
HOLIDAY_DEMAND_MULTIPLIER = 1.35
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_OFFSETS = (0, 1)
NOISE_AMPLITUDE = 0.03


def stl_decompose(values: Sequence[float], period: int = 7, robust_iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components."""
    y = pd.Series([float(value) for value in values], dtype=float)
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series is too short for the requested period")

    positions = pd.Series([i % period for i in range(n)], index=y.index)
    weights = pd.Series(1.0, index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(0.0, index=y.index)
    resid = pd.Series(0.0, index=y.index)

    for _ in range(robust_iterations + 1):
        deseasonalised = y - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = y - trend

        cycle_means: Dict[int, float] = {}
        for position in range(period):
            mask = positions == position
            w = weights[mask]
            v = detrended[mask]
            total_weight = float(w.sum())
            cycle_means[position] = float((w * v).sum() / total_weight) if total_weight > 0 else 0.0
        centre = sum(cycle_means.values()) / period
        seasonal = positions.map(lambda p: cycle_means[p] - centre).astype(float)

        resid = y - trend - seasonal
        mad = float(resid.abs().median())
        if mad == 0:
            break
        u = resid / (6.0 * mad)
        weights = ((1 - u ** 2) ** 2).where(u.abs() < 1, 0.0)

    return pd.DataFrame({"observed": y, "trend": trend, "seasonal": seasonal, "resid": resid})


def _is_holiday(day_index: int) -> bool:
    return day_index % HOLIDAY_CYCLE_DAYS in HOLIDAY_OFFSETS


def compute_fluctuation_curves(base_daily_orders: float, weeks: int = 8, seed: int = 2024) -> Dict[str, object]:
    """Build normalised weekday / weekend / holiday volume factors.

    A deterministic synthetic order history around ``base_daily_orders`` is
    generated (weekly demand profile, holiday uplift, small noise), decomposed
    with :func:`stl_decompose`, and the observed/trend ratios are averaged per
    period type. Factors are normalised so the weekly mean factor equals 1.
    """
    if base_daily_orders <= 0:
        return {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0, "daily": [1.0] * 7}

    rng = random.Random(seed)
    n = weeks * 7
    holiday_flags = [_is_holiday(i) for i in range(n)]

    values: List[float] = []
    for i in range(n):
        multiplier = WEEKLY_DEMAND_PROFILE[i % 7]
        if holiday_flags[i]:
            multiplier *= HOLIDAY_DEMAND_MULTIPLIER
        noise = 1.0 + rng.uniform(-NOISE_AMPLITUDE, NOISE_AMPLITUDE)
        values.append(base_daily_orders * multiplier * noise)

    decomposed = stl_decompose(values, period=7)
    ratio = decomposed["observed"] / decomposed["trend"]

    day_samples: Dict[int, List[float]] = {d: [] for d in range(7)}
    holiday_samples: List[float] = []
    for i in range(n):
        value = float(ratio.iloc[i])
        if holiday_flags[i]:
            holiday_samples.append(value)
        else:
            day_samples[i % 7].append(value)

    daily_raw = [mean(day_samples[d]) if day_samples[d] else 1.0 for d in range(7)]
    holiday_raw = mean(holiday_samples) if holiday_samples else 1.0
    weekly_mean = mean(daily_raw)
    if weekly_mean <= 0:
        weekly_mean = 1.0

    daily = [value / weekly_mean for value in daily_raw]
    weekday = mean(daily[i] for i in WEEKDAY_INDEXES)
    weekend = mean(daily[i] for i in WEEKEND_INDEXES)
    holiday = holiday_raw / weekly_mean

    return {
        "weekday": float(weekday),
        "weekend": float(weekend),
        "holiday": float(holiday),
        "daily": [float(value) for value in daily],
    }
