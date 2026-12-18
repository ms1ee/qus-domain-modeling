"""STL-style time series decomposition producing weekday/weekend/holiday curves.

The decomposition is a simplified STL: an inner loop that estimates the
seasonal component by cycle-subseries means (excluding flagged holiday
observations for robustness) and the trend by a centred moving average of
one period. Holiday and weekday indices are derived from the decomposition.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

PERIOD = 7
HISTORY_DAYS = 56  # eight weeks of synthetic baseline history
HOLIDAY_DAYS = (14, 15, 16, 42, 43)  # indexes inside the baseline history
DAY_PROFILE = (0.92, 0.90, 0.93, 0.95, 1.08, 1.25, 1.20)  # Mon..Sun
HOLIDAY_BOOST = 1.35
WEEKEND_HOURS_BOOST = 1.15
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HOURLY_WEIGHTS = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 0.6, 1.0, 0.5, 0.8, 2.0,
    2.8, 2.2, 0.9, 0.6, 0.7, 1.4, 2.6, 2.4, 1.2, 0.6, 0.3, 0.1,
)


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average with shrinking windows at the edges."""
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    values: Sequence[float],
    period: int = PERIOD,
    iterations: int = 3,
    mask: Optional[Sequence[bool]] = None,
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    ``mask[i] == True`` marks observations (e.g. holidays) that are excluded
    from the seasonal estimation so that they do not distort weekday patterns.
    """
    n = len(values)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")
    mask = list(mask) if mask is not None else [False] * n
    trend = [sum(values) / n] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [values[i] - trend[i] for i in range(n)]
        phase_means: List[float] = []
        for p in range(period):
            indexes = [i for i in range(p, n, period) if not mask[i]]
            if not indexes:
                indexes = list(range(p, n, period))
            phase_means.append(sum(detrended[i] for i in indexes) / len(indexes))
        centre = sum(phase_means) / period
        phase_means = [m - centre for m in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]
        deseasonalised = [values[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, period)
    remainder = [values[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def _hourly_split(daily_orders: float, weekend_like: bool) -> List[float]:
    weights = []
    for hour, weight in enumerate(HOURLY_WEIGHTS):
        boost = WEEKEND_HOURS_BOOST if weekend_like and (11 <= hour <= 14 or 17 <= hour <= 20) else 1.0
        weights.append(weight * boost)
    total = sum(weights) or 1.0
    return [round(daily_orders * w / total, 2) for w in weights]


def _curve(index: float, base: float, weekend_like: bool) -> Dict[str, object]:
    daily = base * index
    return {
        "index": round(index, 4),
        "daily_orders": round(daily, 2),
        "hourly_orders": _hourly_split(daily, weekend_like),
    }


def build_fluctuation_curves(daily_orders: float) -> Dict[str, object]:
    """Build weekday, weekend and holiday order fluctuation curves.

    The baseline history is generated from the predicted average daily
    orders and the default day-of-week profile (no POS history is stored in
    the project). STL decomposition is then applied to estimate the weekly
    seasonal indices and the holiday index.
    """
    base = max(float(daily_orders), 0.0)
    if base <= 0:
        zero = {"index": 1.0, "daily_orders": 0.0, "hourly_orders": [0.0] * 24}
        return {
            "weekday": dict(zero),
            "weekend": dict(zero),
            "holiday": dict(zero),
            "seasonal_indices": {name: 1.0 for name in DAY_NAMES},
        }

    mean_profile = sum(DAY_PROFILE) / PERIOD
    weights = [p / mean_profile for p in DAY_PROFILE]
    holiday_set = set(HOLIDAY_DAYS)
    history = [
        base * weights[i % PERIOD] * (HOLIDAY_BOOST if i in holiday_set else 1.0)
        for i in range(HISTORY_DAYS)
    ]
    mask = [i in holiday_set for i in range(HISTORY_DAYS)]
    parts = stl_decompose(history, period=PERIOD, mask=mask)
    trend = parts["trend"]
    seasonal = parts["seasonal"]

    level = sum(trend) / len(trend)
    if level <= 0:
        level = base
    phase_index = [(level + seasonal[p]) / level for p in range(PERIOD)]
    weekday_index = sum(phase_index[:5]) / 5.0
    weekend_index = sum(phase_index[5:]) / 2.0

    ratios = []
    for i in HOLIDAY_DAYS:
        fitted = trend[i] + seasonal[i]
        if fitted > 0:
            ratios.append(history[i] / fitted)
    holiday_index = sum(ratios) / len(ratios) if ratios else 1.0

    return {
        "weekday": _curve(weekday_index, base, weekend_like=False),
        "weekend": _curve(weekend_index, base, weekend_like=True),
        "holiday": _curve(holiday_index, base, weekend_like=True),
        "seasonal_indices": {
            name: round(phase_index[i], 4) for i, name in enumerate(DAY_NAMES)
        },
    }
