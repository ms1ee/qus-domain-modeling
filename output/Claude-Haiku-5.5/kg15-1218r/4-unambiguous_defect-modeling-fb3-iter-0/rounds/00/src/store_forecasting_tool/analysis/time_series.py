"""Order volume fluctuation curves via a simplified STL-style decomposition.

The decomposition splits a synthetic hourly order history into trend, seasonal
(hour-of-day) and residual components. The seasonal component of each period
type (weekday, weekend, holiday) is scaled to the forecast daily volume.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

PERIOD_TYPES = ("weekday", "weekend", "holiday")
PERIOD_VOLUME_MULTIPLIER = {"weekday": 1.0, "weekend": 1.18, "holiday": 1.35}
HISTORY_DAYS = 28
HOURS_PER_DAY = 24
BASE_LEVEL = 0.04
BASE_SEED = 20240101

# (peak hour, peak weight, peak width in hours) per period type.
PEAK_PROFILES: Dict[str, List[tuple]] = {
    "weekday": [(12.0, 1.0, 1.5), (18.0, 1.2, 1.8)],
    "weekend": [(12.5, 1.1, 2.0), (15.0, 0.4, 2.0), (18.5, 1.3, 2.0)],
    "holiday": [(11.5, 0.9, 2.2), (13.0, 1.0, 1.8), (15.5, 0.5, 2.0), (18.5, 1.4, 2.2)],
}


@dataclass
class VolumeCurve:
    """Hourly order volume curve for one period type."""

    period_type: str
    order_volumes: List[float]


def _hourly_shape(period_type: str) -> List[float]:
    """Hour-of-day demand shape built from Gaussian meal peaks."""
    peaks = PEAK_PROFILES[period_type]
    shape: List[float] = []
    for hour in range(HOURS_PER_DAY):
        value = BASE_LEVEL
        for center, weight, width in peaks:
            value += weight * math.exp(-((hour + 0.5 - center) ** 2) / (2.0 * width * width))
        shape.append(value)
    return shape


def _synthetic_history(shape: List[float], days: int, seed: int) -> List[float]:
    """Build a deterministic hourly order history with weekly cycle, drift and noise."""
    rng = random.Random(seed)
    history: List[float] = []
    for day in range(days):
        weekly = 1.0 + 0.05 * math.sin(2.0 * math.pi * day / 7.0)
        drift = 1.0 + 0.002 * day
        for hour in range(HOURS_PER_DAY):
            noise = 1.0 + rng.uniform(-0.05, 0.05)
            history.append(shape[hour] * weekly * drift * noise)
    return history


def stl_like_decompose(series: List[float], period: int = HOURS_PER_DAY) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Trend: centered moving average over one cycle.
    Seasonal: average detrended (ratio) value per position within the cycle,
    normalized to mean 1.
    Residual: observed / (trend * seasonal).
    """
    s = pd.Series(series, dtype=float)
    trend = s.rolling(window=period, center=True, min_periods=max(1, period // 2)).mean()
    trend = trend.bfill().ffill()
    ratio = s / trend
    positions = [i % period for i in range(len(s))]
    seasonal_raw = ratio.groupby(positions).mean().reindex(range(period))
    seasonal = [float(v) for v in seasonal_raw.tolist()]
    mean_seasonal = sum(seasonal) / period
    seasonal = [v / mean_seasonal for v in seasonal]
    trend_values = trend.tolist()
    residual = [
        float(s.iloc[i]) / (float(trend_values[i]) * seasonal[positions[i]])
        for i in range(len(s))
    ]
    return {"trend": trend_values, "seasonal": seasonal, "residual": residual}


def build_volume_curves(daily_orders: float) -> List[VolumeCurve]:
    """Build hourly order volume curves for weekday, weekend and holiday.

    Each curve sums to the forecast daily order volume times the period multiplier.
    """
    curves: List[VolumeCurve] = []
    for index, period_type in enumerate(PERIOD_TYPES):
        shape = _hourly_shape(period_type)
        history = _synthetic_history(shape, HISTORY_DAYS, seed=BASE_SEED + index)
        decomposition = stl_like_decompose(history)
        seasonal = decomposition["seasonal"]
        total_orders = max(0.0, float(daily_orders)) * PERIOD_VOLUME_MULTIPLIER[period_type]
        weight_sum = sum(seasonal)
        volumes = [round(total_orders * v / weight_sum, 2) for v in seasonal]
        curves.append(VolumeCurve(period_type=period_type, order_volumes=volumes))
    return curves
