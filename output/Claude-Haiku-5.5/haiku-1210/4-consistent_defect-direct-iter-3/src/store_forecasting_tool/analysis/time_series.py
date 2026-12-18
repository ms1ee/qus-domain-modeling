"""Time-series decomposition (simplified STL) for daily order fluctuation curves."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

# Relative day-of-week demand shape, Monday..Sunday (not normalized).
WEEKDAY_PATTERN = (0.90, 0.88, 0.92, 0.95, 1.12, 1.28, 1.15)
HOLIDAY_MULTIPLIER = 1.35
HISTORY_WEEKS = 8
# Holiday days inside the synthetic 8-week history (indices from the first Monday).
HOLIDAY_INDICES = (10, 11, 38, 39)
PERIOD = 7


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    half = window // 2
    n = len(values)
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: Sequence[float], period: int = PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """Additive STL-style decomposition into trend, seasonal and residual components.

    Implements the core STL loop: cycle-subseries smoothing for the seasonal component
    and a centered moving average (window = period) for the trend, iterated until stable.
    Robustness weights are omitted for this simplified version.
    """
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    window = period if period % 2 == 1 else period + 1
    trend = _centered_moving_average(y, window)
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [y[i] - trend[i] for i in range(n)]
        sums = [0.0] * period
        counts = [0] * period
        for i, value in enumerate(detrended):
            sums[i % period] += value
            counts[i % period] += 1
        means = [sums[p] / counts[p] for p in range(period)]
        center = sum(means) / period
        phase_effect = [m - center for m in means]
        seasonal = [phase_effect[i % period] for i in range(n)]
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalized, window)

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_fluctuation_curves(base_daily_orders: float) -> Dict[str, Any]:
    """Generate weekday / weekend / holiday order fluctuation curves via STL.

    A synthetic multi-week history is built around the base average daily orders
    (weekly pattern plus holiday uplift), decomposed with STL, and the resulting
    day-of-week profile (mean 1.0) and holiday factor are scaled to the base level.
    """
    base = max(float(base_daily_orders), 0.0)
    total_days = HISTORY_WEEKS * PERIOD
    mean_pattern = sum(WEEKDAY_PATTERN) / PERIOD

    if base == 0.0:
        zeros = [0.0] * PERIOD
        return {
            "weekday": 0.0,
            "weekend": 0.0,
            "holiday": 0.0,
            "holiday_factor": HOLIDAY_MULTIPLIER,
            "daily_profile": [1.0] * PERIOD,
            "daily_orders": zeros,
        }

    history: List[float] = []
    for i in range(total_days):
        value = base * WEEKDAY_PATTERN[i % PERIOD] / mean_pattern
        if i in HOLIDAY_INDICES:
            value *= HOLIDAY_MULTIPLIER
        history.append(value)

    decomposition = stl_decompose(history, period=PERIOD)
    trend_level = sum(decomposition["trend"]) / total_days
    phase_effect = decomposition["seasonal"][:PERIOD]
    raw_profile = [1.0 + effect / trend_level for effect in phase_effect]
    normalizer = sum(raw_profile) / PERIOD
    profile = [value / normalizer for value in raw_profile]

    ratios: List[float] = []
    for i in HOLIDAY_INDICES:
        expected = decomposition["trend"][i] + decomposition["seasonal"][i]
        if expected > 0:
            ratios.append(history[i] / expected)
    holiday_factor = sum(ratios) / len(ratios) if ratios else HOLIDAY_MULTIPLIER

    daily_orders = [base * p for p in profile]
    weekday = sum(daily_orders[:5]) / 5.0
    weekend = sum(daily_orders[5:]) / 2.0
    return {
        "weekday": weekday,
        "weekend": weekend,
        "holiday": base * holiday_factor,
        "holiday_factor": holiday_factor,
        "daily_profile": profile,
        "daily_orders": daily_orders,
    }
