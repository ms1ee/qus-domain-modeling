"""STL-style time series decomposition and demand curve generation.

Implemented with the standard library only so that the forecasting engine
does not depend on any third-party package at import time.
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence

TIME_PERIOD_TYPES = ("weekday", "weekend", "holiday")
WEEK_PATTERN = (0.90, 0.92, 0.94, 0.95, 1.00, 1.18, 1.20)  # Monday .. Sunday
TYPE_FACTORS = {"weekday": 1.0, "weekend": 1.12, "holiday": 1.35}
SEASONAL_PERIODS = {"weekday": 5, "weekend": 2, "holiday": 7}
WEEKS_OF_HISTORY = 4


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centered moving average with partial windows at the edges (min_periods=1)."""
    n = len(values)
    half_lo = (window - 1) // 2
    half_hi = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half_lo)
        hi = min(n, i + half_hi + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(values: Sequence[float], period: int, iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    The procedure follows the backfitting idea of STL: the trend is a centred
    moving average of the de-seasonalised series, the seasonal component is the
    mean detrended value per position in the cycle, and the process is repeated.
    """
    series = [float(v) for v in values]
    n = len(series)
    if n == 0:
        return {"trend": [], "seasonal": [], "residual": []}
    period = max(2, min(int(period), max(2, n // 2)))

    seasonal = [0.0] * n
    trend = list(series)
    for _ in range(iterations):
        deseasonal = [s - q for s, q in zip(series, seasonal)]
        trend = _centered_moving_average(deseasonal, period)
        detrended = [s - t for s, t in zip(series, trend)]

        sums = [0.0] * period
        counts = [0] * period
        for i, value in enumerate(detrended):
            sums[i % period] += value
            counts[i % period] += 1
        profile = [sums[k] / counts[k] if counts[k] else 0.0 for k in range(period)]
        mean_profile = sum(profile) / period
        profile = [p - mean_profile for p in profile]
        seasonal = [profile[i % period] for i in range(n)]

    residual = [s - t - q for s, t, q in zip(series, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def generate_daily_series(base_orders: float, period_type: str, weeks: int = WEEKS_OF_HISTORY) -> List[float]:
    """Generate a deterministic daily order series for a time period type."""
    values: List[float] = []
    for _ in range(weeks):
        for dow in range(7):
            if period_type == "weekday" and dow >= 5:
                continue
            if period_type == "weekend" and dow < 5:
                continue
            idx = len(values)
            growth = 1.0 + 0.004 * idx
            wobble = 1.0 + 0.02 * math.sin(1.7 * idx)
            values.append(base_orders * TYPE_FACTORS[period_type] * WEEK_PATTERN[dow] * growth * wobble)
    return values


def _slope(values: Sequence[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(range(n), values))
    var = sum((x - mean_x) ** 2 for x in range(n))
    return cov / var if var else 0.0


def build_demand_curves(base_orders: float) -> Dict[str, dict]:
    """Build decomposed order volume curves for weekdays, weekends and holidays."""
    curves: Dict[str, dict] = {}
    for period_type in TIME_PERIOD_TYPES:
        observed = generate_daily_series(base_orders, period_type)
        parts = stl_decompose(observed, SEASONAL_PERIODS[period_type])
        slope = _slope(parts["trend"])
        seasonal_amplitude = (max(parts["seasonal"]) - min(parts["seasonal"])) if parts["seasonal"] else 0.0
        rmse = math.sqrt(sum(r * r for r in parts["residual"]) / len(parts["residual"])) if parts["residual"] else 0.0
        mean_orders = sum(observed) / len(observed) if observed else 0.0
        curves[period_type] = {
            "time_period_type": period_type,
            "trend_component": f"slope {slope:+.3f} orders/day per day",
            "seasonal_component": f"amplitude {seasonal_amplitude:.2f} orders (period {SEASONAL_PERIODS[period_type]})",
            "residual_component": f"rmse {rmse:.2f} orders",
            "mean_orders": mean_orders,
            "observed": observed,
            "trend": parts["trend"],
            "seasonal": parts["seasonal"],
            "residual": parts["residual"],
        }
    return curves
