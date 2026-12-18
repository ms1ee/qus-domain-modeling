"""STL-style time series decomposition used for order volume fluctuation curves."""

from __future__ import annotations

import random
from typing import Dict, List, Sequence

import pandas as pd

HOLIDAY_DAYS = {21, 22, 23}
PERIOD_TYPES = ("weekday", "weekend", "holiday")
TYPE_MULTIPLIERS = {"weekday": 1.0, "weekend": 1.2, "holiday": 1.45}


def stl_decompose(values: Sequence[float], period: int = 7) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    The trend is a centred moving average of length ``period``; the seasonal
    component is the mean detrended value at each position in the cycle,
    centred to zero mean; the residual is what remains.
    """
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    trend = trend.ffill().bfill()

    detrended = series - trend
    positions = [i % period for i in range(n)]
    seasonal_means = detrended.groupby(positions).mean()
    seasonal_means = seasonal_means.reindex(range(period)).fillna(0.0)
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = [float(seasonal_means.iloc[i % period]) for i in range(n)]

    residual = series - trend - pd.Series(seasonal, index=series.index)
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": seasonal,
        "residual": [float(v) for v in residual.tolist()],
    }


def _day_type(day: int) -> str:
    if day in HOLIDAY_DAYS:
        return "holiday"
    if day % 7 >= 5:
        return "weekend"
    return "weekday"


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def build_fluctuation_curves(
    base_orders: float,
    weeks: int = 4,
    period: int = 7,
    seed: int = 2024,
) -> Dict[str, List[float]]:
    """Build daily order volume curves for weekday, weekend and holiday periods.

    A synthetic multi-week demand history is generated around ``base_orders``,
    decomposed with the STL-style routine, and the reconstructed (trend + seasonal)
    level of each period type is used to scale the base volume.
    """
    base = max(0.0, float(base_orders))
    if base == 0.0:
        return {name: [0.0] * period for name in PERIOD_TYPES}

    rng = random.Random(seed)
    total_days = weeks * period
    day_types = [_day_type(day) for day in range(total_days)]
    values = [
        base * TYPE_MULTIPLIERS[day_type] * (1.0 + rng.gauss(0.0, 0.03))
        for day_type in day_types
    ]

    parts = stl_decompose(values, period=period)
    reconstructed = [t + s for t, s in zip(parts["trend"], parts["seasonal"])]
    overall = _mean(reconstructed) or 1.0

    curves: Dict[str, List[float]] = {}
    for period_name in PERIOD_TYPES:
        indices = [i for i, day_type in enumerate(day_types) if day_type == period_name]
        if indices:
            relative = _mean([reconstructed[i] for i in indices]) / overall
        else:
            relative = TYPE_MULTIPLIERS[period_name]
        curve = []
        for slot in range(period):
            seasonal_adjust = parts["seasonal"][slot] / overall
            curve.append(max(0.0, base * relative * (1.0 + seasonal_adjust)))
        curves[period_name] = curve
    return curves
