"""Seasonal-trend decomposition (STL-style) for daily order volume curves.

A full LOESS-based STL needs third-party packages, so this module implements the same
decomposition idea with pandas only: a centred moving-average trend with a period of
seven days, and phase-averaged multiplicative weekly seasonality normalised to mean 1.
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence

import pandas as pd

SEASONAL_PERIOD = 7
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_PATTERN = (0.92, 0.94, 0.96, 1.02, 1.12, 1.26, 1.18)
HOLIDAY_MULTIPLIER = 1.15
HISTORY_WEEKS = 8
DECOMPOSITION_METHOD = (
    "STL-style seasonal-trend decomposition (centred 7-day moving-average trend, "
    "phase-averaged multiplicative weekly seasonality)"
)


def decompose_series(values: Sequence[float], period: int = SEASONAL_PERIOD) -> Dict[str, List[float]]:
    """Decompose a daily series into trend, seasonal (per phase, mean 1) and residual."""
    count = len(values)
    if count < 2 * period:
        raise ValueError(f"At least {2 * period} observations are required for decomposition.")

    series = pd.Series([float(v) for v in values], dtype="float64")
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    safe_trend = trend.where(trend > 0, 1.0)
    ratio = series / safe_trend

    phases = [i % period for i in range(count)]
    seasonal_raw = ratio.groupby(phases).mean().reindex(range(period)).fillna(1.0)
    seasonal_mean = float(seasonal_raw.mean()) or 1.0
    seasonal = [float(seasonal_raw.iloc[p]) / seasonal_mean for p in range(period)]

    trend_list = [float(v) for v in safe_trend.tolist()]
    residual: List[float] = []
    for i in range(count):
        denominator = trend_list[i] * seasonal[phases[i]]
        residual.append(float(series.iloc[i]) / denominator if denominator else 1.0)

    return {"trend": trend_list, "seasonal": seasonal, "residual": residual}


def build_weekly_order_curves(base_daily_orders: float) -> Dict[str, object]:
    """Generate weekday / weekend / holiday order volume curves from a base daily volume.

    A deterministic eight-week daily history is generated from the base volume using the
    weekly demand pattern, a gentle growth trend and a small periodic wobble. The history
    is decomposed, and the resulting seasonal profile is scaled so its weekly average
    equals the base daily order volume.
    """
    base = float(base_daily_orders)
    if base <= 0:
        return {
            "weekly_profile": [0.0] * SEASONAL_PERIOD,
            "order_volume_curves": {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0},
            "decomposition_method": DECOMPOSITION_METHOD,
        }

    history: List[float] = []
    for i in range(HISTORY_WEEKS * SEASONAL_PERIOD):
        growth = 1.0 + 0.002 * i
        wobble = 1.0 + 0.02 * math.sin(0.9 * i)
        history.append(base * WEEKLY_PATTERN[i % SEASONAL_PERIOD] * growth * wobble)

    parts = decompose_series(history)
    profile = [base * factor for factor in parts["seasonal"]]
    weekday = sum(profile[:5]) / 5.0
    weekend = sum(profile[5:]) / 2.0
    holiday = weekend * HOLIDAY_MULTIPLIER

    return {
        "weekly_profile": profile,
        "order_volume_curves": {"weekday": weekday, "weekend": weekend, "holiday": holiday},
        "decomposition_method": DECOMPOSITION_METHOD,
    }
