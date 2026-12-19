"""STL-style time series decomposition and order fluctuation curves.

Historical daily orders are not available in the project file, so a
deterministic synthetic history is generated from the baseline daily orders
using a weekly pattern, mild noise and holiday uplifts. That history is then
decomposed (trend / seasonal / residual) to derive day-type indices for
weekdays, weekends and holidays, and hourly curves are produced for each type.
"""

from __future__ import annotations

import random
from typing import Dict, List, Sequence

import pandas as pd

from ..core.settings import get_settings

WEEKDAY_PATTERN: List[float] = [0.92, 0.90, 0.95, 1.00, 1.08, 1.25, 1.20]  # Mon..Sun
HISTORY_WEEKS = 8
HOLIDAY_INDEXES = (3, 4, 5, 31, 32, 33)  # synthetic holiday positions in the history
PERIODS = ("weekday", "weekend", "holiday")
HOURLY_PROFILE = [
    ("10:00", 0.40), ("11:00", 0.90), ("12:00", 1.60), ("13:00", 1.20),
    ("14:00", 0.60), ("15:00", 0.45), ("16:00", 0.50), ("17:00", 0.70),
    ("18:00", 1.20), ("19:00", 1.70), ("20:00", 1.40), ("21:00", 0.70),
]


def _phase_means(values: Sequence[float], period: int) -> List[float]:
    sums = [0.0] * period
    counts = [0] * period
    for i, value in enumerate(values):
        sums[i % period] += value
        counts[i % period] += 1
    means = [sums[p] / counts[p] if counts[p] else 0.0 for p in range(period)]
    centre = sum(means) / period
    return [m - centre for m in means]


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, List[float]]:
    """Simplified STL decomposition (inner loop of Cleveland et al., 1990).

    The trend is a centred moving average of the de-seasonalised series, and
    the seasonal component is the cycle-subseries mean of the detrended series.
    Returns lists of equal length for trend, seasonal and residual.
    """
    series = [float(v) for v in values]
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")
    seasonal = [0.0] * n
    trend = [sum(series) / n] * n
    for _ in range(iterations):
        deseasoned = pd.Series([series[i] - seasonal[i] for i in range(n)])
        trend = deseasoned.rolling(window=period, center=True, min_periods=1).mean().tolist()
        detrended = [series[i] - trend[i] for i in range(n)]
        phase = _phase_means(detrended, period)
        seasonal = [phase[i % period] for i in range(n)]
    residual = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def generate_synthetic_history(base_orders: float, holiday_uplift: float,
                               weeks: int = HISTORY_WEEKS, seed: int = 7) -> List[float]:
    """Create a deterministic daily order history around the baseline."""
    rng = random.Random(seed)
    history: List[float] = []
    for day in range(weeks * 7):
        value = base_orders * WEEKDAY_PATTERN[day % 7] * (1.0 + rng.uniform(-0.04, 0.04))
        if day in HOLIDAY_INDEXES:
            value *= holiday_uplift
        history.append(value)
    return history


def decompose_day_types(history: Sequence[float]) -> Dict[str, object]:
    """Derive day-type factors (relative to an average day) from the history."""
    decomposition = stl_decompose(history)
    trend = decomposition["trend"]
    n = len(history)
    ratios = [history[i] / max(trend[i], 1e-9) for i in range(n)]

    dow_raw = []
    for day in range(7):
        members = [ratios[i] for i in range(n) if i % 7 == day]
        dow_raw.append(sum(members) / len(members) if members else 1.0)
    average = sum(dow_raw) / 7.0
    dow_index = [v / average for v in dow_raw] if average > 0 else [1.0] * 7

    holiday_points = [i for i in HOLIDAY_INDEXES if i < n]
    if holiday_points:
        holiday = sum(ratios[i] / max(dow_index[i % 7], 1e-9) for i in holiday_points) / len(holiday_points)
    else:
        holiday = 1.0

    weekday = sum(dow_index[:5]) / 5.0
    weekend = sum(dow_index[5:]) / 2.0
    return {
        "factors": {"weekday": weekday, "weekend": weekend, "holiday": holiday},
        "dow_index": dow_index,
    }


def build_order_fluctuation_curves(daily_orders: float) -> Dict[str, object]:
    """Build day-type order curves whose weekly average equals ``daily_orders``."""
    settings = get_settings()
    orders = max(0.0, float(daily_orders))
    if orders == 0.0:
        zero_curves = {
            period: {"daily_orders": 0.0, "hourly": [(hour, 0.0) for hour, _ in HOURLY_PROFILE]}
            for period in PERIODS
        }
        return {"factors": {p: 1.0 for p in PERIODS}, "dow_index": [1.0] * 7, "curves": zero_curves}

    history = generate_synthetic_history(orders, settings.holiday_uplift)
    decomposed = decompose_day_types(history)
    factors = decomposed["factors"]

    profile_total = sum(weight for _, weight in HOURLY_PROFILE)
    curves: Dict[str, Dict[str, object]] = {}
    for period in PERIODS:
        total = orders * float(factors[period])
        hourly = [
            (hour, round(total * weight / profile_total, 2))
            for hour, weight in HOURLY_PROFILE
        ]
        curves[period] = {"daily_orders": total, "hourly": hourly}

    return {
        "factors": {k: float(v) for k, v in factors.items()},
        "dow_index": [float(v) for v in decomposed["dow_index"]],
        "curves": curves,
    }
