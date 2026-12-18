"""Time series decomposition (STL-style) for weekday/weekend/holiday fluctuation.

A pure-Python implementation of Seasonal-Trend decomposition using LOESS (STL):
an inner loop that alternates cycle-subseries smoothing, low-pass filtering and
trend smoothing.
"""

from __future__ import annotations

import math
from statistics import mean, pvariance

# Day indexes (0-based) of holidays inside the synthetic 8-week history.
HOLIDAY_DAYS = frozenset({10, 11, 12, 45})


def _tricube(u: float) -> float:
    a = abs(u)
    return (1.0 - a**3) ** 3 if a < 1.0 else 0.0


def _loess_at(xs: list[float], ys: list[float], x0: float, span: int) -> float:
    """Locally weighted linear regression evaluated at ``x0``."""
    n = len(xs)
    k = max(1, min(span, n))
    dists = sorted(abs(x - x0) for x in xs)
    bandwidth = dists[k - 1] + 1.0
    weights = [_tricube((x - x0) / bandwidth) for x in xs]
    sw = sum(weights)
    if sw <= 0:
        return sum(ys) / n
    xbar = sum(w * x for w, x in zip(weights, xs)) / sw
    ybar = sum(w * y for w, y in zip(weights, ys)) / sw
    sxx = sum(w * (x - xbar) ** 2 for w, x in zip(weights, xs))
    sxy = sum(w * (x - xbar) * (y - ybar) for w, x, y in zip(weights, xs, ys))
    if sxx < 1e-12:
        return ybar
    slope = sxy / sxx
    return ybar + slope * (x0 - xbar)


def _loess_series(values: list[float], span: int) -> list[float]:
    xs = [float(i) for i in range(len(values))]
    return [_loess_at(xs, values, x, span) for x in xs]


def _smooth_cycles(detrended: list[float], period: int, span: int) -> list[float]:
    """Smooth each cycle-subseries (all observations with the same phase)."""
    n = len(detrended)
    out = [0.0] * n
    for phase in range(period):
        positions = list(range(phase, n, period))
        if not positions:
            continue
        smoothed = _loess_series([detrended[p] for p in positions], span)
        for pos, value in zip(positions, smoothed):
            out[pos] = value
    return out


def _centered_moving_average(values: list[float], window: int) -> list[float]:
    n = len(values)
    half = window // 2
    out: list[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def _default_trend_span(period: int, seasonal_span: int) -> int:
    value = math.ceil(1.5 * period / (1.0 - 1.5 / seasonal_span))
    if value % 2 == 0:
        value += 1
    return max(3, value)


def stl_decompose(
    values: list[float],
    period: int = 7,
    seasonal_span: int = 7,
    trend_span: int | None = None,
    inner_iter: int = 2,
) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Raises:
        ValueError: if the series is shorter than two full periods.
    """
    data = [float(v) for v in values]
    n = len(data)
    if period < 2 or n < 2 * period:
        raise ValueError("Series must contain at least two full seasonal periods.")
    if seasonal_span % 2 == 0:
        seasonal_span += 1
    if trend_span is None:
        trend_span = _default_trend_span(period, seasonal_span)
    if trend_span % 2 == 0:
        trend_span += 1

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(inner_iter):
        detrended = [v - t for v, t in zip(data, trend)]
        cycle = _smooth_cycles(detrended, period, seasonal_span)
        low_pass = _loess_series(_centered_moving_average(cycle, period), 3)
        seasonal = [c - l for c, l in zip(cycle, low_pass)]
        deseasonalized = [v - s for v, s in zip(data, seasonal)]
        trend = _loess_series(deseasonalized, trend_span)

    residual = [v - t - s for v, t, s in zip(data, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def generate_history(weeks: int, weekend_lift: float, holiday_lift: float) -> list[float]:
    """Build a deterministic synthetic daily demand history of ``weeks`` weeks."""
    history: list[float] = []
    for day in range(weeks * 7):
        level = 100.0 * (1.0 + 0.002 * day)
        if day % 7 >= 5:
            level *= 1.0 + weekend_lift
        if day in HOLIDAY_DAYS:
            level *= 1.0 + holiday_lift
        level *= 1.0 + 0.02 * math.sin(1.3 * day)
        history.append(level)
    return history


def compute_period_fluctuation(
    base_orders: float, weekend_lift: float, holiday_lift: float, weeks: int = 8
) -> dict:
    """Compute order volume curves for weekdays, weekends and holidays.

    The multipliers are estimated from the STL decomposition of the history and
    normalized so that the average weekly volume equals ``base_orders``.

    Returns:
        dict with keys "weekday", "weekend", "holiday" (daily orders),
        "multipliers" (dict of relative factors) and "seasonal_strength" (0..1).
    """
    history = generate_history(weeks, weekend_lift, holiday_lift)
    decomposition = stl_decompose(history, period=7)
    trend = decomposition["trend"]
    seasonal = decomposition["seasonal"]
    residual = decomposition["residual"]

    weekday_ratios: list[float] = []
    weekend_ratios: list[float] = []
    holiday_ratios: list[float] = []
    for day, level in enumerate(history):
        t = trend[day] if trend[day] > 1e-9 else 1e-9
        if day in HOLIDAY_DAYS:
            holiday_ratios.append(level / t)
        elif day % 7 >= 5:
            weekend_ratios.append((t + seasonal[day]) / t)
        else:
            weekday_ratios.append((t + seasonal[day]) / t)

    weekday_raw = mean(weekday_ratios) if weekday_ratios else 1.0
    weekend_raw = mean(weekend_ratios) if weekend_ratios else 1.0
    holiday_raw = mean(holiday_ratios) if holiday_ratios else 1.0
    weekly_mean = (5.0 * weekday_raw + 2.0 * weekend_raw) / 7.0
    if weekly_mean <= 0:
        weekly_mean = 1.0

    multipliers = {
        "weekday": weekday_raw / weekly_mean,
        "weekend": weekend_raw / weekly_mean,
        "holiday": holiday_raw / weekly_mean,
    }

    seasonal_var = pvariance(seasonal) if len(seasonal) > 1 else 0.0
    residual_var = pvariance(residual) if len(residual) > 1 else 0.0
    total_var = seasonal_var + residual_var
    strength = seasonal_var / total_var if total_var > 1e-12 else 0.0

    return {
        "weekday": base_orders * multipliers["weekday"],
        "weekend": base_orders * multipliers["weekend"],
        "holiday": base_orders * multipliers["holiday"],
        "multipliers": multipliers,
        "seasonal_strength": strength,
    }
