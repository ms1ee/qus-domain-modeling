"""Simplified STL (seasonal-trend decomposition using LOESS-style smoothing).

The implementation uses only the Python standard library. It decomposes a
series into trend, seasonal and residual components with robust iterations,
and derives weekday / weekend / holiday order fluctuation curves from it.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_PROFILE = (0.90, 0.88, 0.92, 0.95, 1.10, 1.25, 1.20)
HOLIDAY_MULTIPLIER = 1.30


def _make_odd(n: int) -> int:
    n = max(3, int(n))
    return n if n % 2 == 1 else n + 1


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centered moving average that shrinks the window at the edges."""
    n = len(values)
    half = window // 2
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        out.append(sum(segment) / len(segment))
    return out


def _weighted_moving_average(
    values: Sequence[float], window: int, weights: Optional[Sequence[float]] = None
) -> List[float]:
    if weights is None:
        return _moving_average(values, window)
    n = len(values)
    half = window // 2
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        weight_sum = sum(weights[lo:hi])
        if weight_sum <= 0:
            out.append(values[i])
        else:
            out.append(sum(values[j] * weights[j] for j in range(lo, hi)) / weight_sum)
    return out


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _bisquare_weights(residuals: Sequence[float]) -> List[float]:
    scale = 6.0 * _median([abs(r) for r in residuals])
    if scale <= 0:
        return [1.0] * len(residuals)
    weights = []
    for r in residuals:
        u = abs(r) / scale
        weights.append((1.0 - u * u) ** 2 if u < 1.0 else 0.0)
    return weights


def stl_decompose(
    values: Sequence[float],
    period: int = 7,
    outer_iterations: int = 2,
    inner_iterations: int = 2,
) -> Dict[str, List[float]]:
    """Decompose ``values`` into trend, seasonal and residual components."""
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("series must cover at least two full periods")

    trend_window = _make_odd(2 * period + 1)
    if trend_window > n:
        trend_window = _make_odd(n if n % 2 == 1 else n - 1)

    seasonal = [0.0] * n
    trend = [0.0] * n
    residual = [0.0] * n
    weights: Optional[List[float]] = None

    for outer in range(outer_iterations + 1):
        for _ in range(inner_iterations):
            # Step 1: trend from the deseasonalised series
            deseasonalised = [y[i] - seasonal[i] for i in range(n)]
            trend = _weighted_moving_average(
                _weighted_moving_average(deseasonalised, trend_window, weights),
                trend_window,
                weights,
            )
            # Step 2: cycle-subseries smoothing of the detrended series
            detrended = [y[i] - trend[i] for i in range(n)]
            cycle_smooth = [0.0] * n
            for k in range(period):
                indices = list(range(k, n, period))
                smoothed = _moving_average([detrended[i] for i in indices], 3)
                for idx, value in zip(indices, smoothed):
                    cycle_smooth[idx] = value
            # Step 3: low-pass filter removes trend leakage from the seasonal part
            low_pass = _moving_average(
                _moving_average(_moving_average(cycle_smooth, period), period), 3
            )
            seasonal = [cycle_smooth[i] - low_pass[i] for i in range(n)]

        residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
        if outer == outer_iterations:
            break
        # Robust reweighting dampens the influence of outliers
        weights = _bisquare_weights(residual)

    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_fluctuation_curves(
    base_orders: float,
    weeks: int = 8,
    profile: Sequence[float] = WEEKDAY_PROFILE,
    holiday_multiplier: float = HOLIDAY_MULTIPLIER,
) -> Dict[str, object]:
    """Generate weekday / weekend / holiday order fluctuation curves.

    A synthetic multi-week order history is built from the weekly profile, then
    decomposed with STL. The seasonal component per day of week, added to the
    mean trend and rescaled so that the weekly average equals ``base_orders``,
    yields the daily curve.
    """
    if base_orders <= 0:
        zero_curve = {name: 0.0 for name in DAY_NAMES}
        return {
            "day_curve": zero_curve,
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
        }

    mean_profile = sum(profile) / len(profile)
    n = weeks * 7
    series = []
    for i in range(n):
        wobble = 1.0 + 0.02 * math.sin(i * 1.3)  # deterministic small fluctuation
        series.append(base_orders * profile[i % 7] / mean_profile * wobble)

    parts = stl_decompose(series, period=7)
    trend_mean = sum(parts["trend"]) / n

    raw_curve = []
    for day in range(7):
        values = [parts["seasonal"][i] for i in range(day, n, 7)]
        raw_curve.append(trend_mean + sum(values) / len(values))

    raw_mean = sum(raw_curve) / 7.0
    scale = base_orders / raw_mean if raw_mean > 0 else 1.0
    curve = [value * scale for value in raw_curve]

    weekday = sum(curve[:5]) / 5.0
    weekend = sum(curve[5:]) / 2.0
    holiday = base_orders * holiday_multiplier

    return {
        "day_curve": {DAY_NAMES[d]: round(curve[d], 2) for d in range(7)},
        "weekday_orders": round(weekday, 2),
        "weekend_orders": round(weekend, 2),
        "holiday_orders": round(holiday, 2),
    }
