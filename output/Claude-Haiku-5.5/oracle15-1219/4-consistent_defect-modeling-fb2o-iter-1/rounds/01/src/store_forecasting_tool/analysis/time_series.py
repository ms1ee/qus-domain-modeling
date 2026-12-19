"""STL-style seasonal-trend decomposition and weekly volume curves.

The decomposition follows the STL structure: an inner loop alternates between
seasonal (cycle-subseries) smoothing and loess-like trend smoothing, and an
outer loop computes bisquare robustness weights from the residuals. It uses only
the Python standard library, plus pandas for calendar handling.
"""
from __future__ import annotations

import random
from typing import Dict, List, Sequence

import pandas as pd

WEEKDAY_PATTERN: Sequence[float] = (0.90, 0.92, 0.94, 0.96, 1.08, 1.25, 1.15)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.40
HOLIDAY_OFFSETS: Sequence[int] = (9, 10)  # day offsets inside the simulated window
SIMULATION_WEEKS = 4
SIMULATION_START = "2024-01-01"  # a Monday
NOISE_SD = 0.03


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _seasonal_component(detrended: List[float], period: int, weights: List[float]) -> List[float]:
    """Weighted mean of each cycle position, centred so that the cycle sums to zero."""
    n = len(detrended)
    cycle = [0.0] * period
    for k in range(period):
        idx = range(k, n, period)
        total_w = sum(weights[i] for i in idx)
        if total_w > 0:
            cycle[k] = sum(weights[i] * detrended[i] for i in idx) / total_w
    centre = sum(cycle) / period
    cycle = [c - centre for c in cycle]
    return [cycle[i % period] for i in range(n)]


def _trend_component(series: List[float], period: int, weights: List[float]) -> List[float]:
    """Tricube-weighted local linear-free smoother (loess-like) with window 2*period+1."""
    n = len(series)
    half = period
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        num = 0.0
        den = 0.0
        for j in range(lo, hi):
            d = abs(j - i) / (half + 1)
            tri = (1.0 - d ** 3) ** 3 if d < 1 else 0.0
            w = tri * weights[j]
            num += w * series[j]
            den += w
        out.append(num / den if den > 0 else series[i])
    return out


def _bisquare_weights(residual: List[float]) -> List[float]:
    abs_res = [abs(r) for r in residual]
    scale = 6.0 * _median(abs_res)
    if scale <= 1e-12:
        return [1.0] * len(residual)
    weights: List[float] = []
    for r in residual:
        u = r / scale
        weights.append((1.0 - u * u) ** 2 if abs(u) < 1 else 0.0)
    return weights


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3,
                  inner_loops: int = 2, robust: bool = True) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    y = [float(v) for v in values]
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series is too short for the requested seasonal period")
    weights = [1.0] * n
    trend = [sum(y) / n] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        for _ in range(inner_loops):
            detrended = [y[i] - trend[i] for i in range(n)]
            seasonal = _seasonal_component(detrended, period, weights)
            deseasonalized = [y[i] - seasonal[i] for i in range(n)]
            trend = _trend_component(deseasonalized, period, weights)
        residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
        if robust:
            weights = _bisquare_weights(residual)
    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_weekly_volume_curves(base_daily_orders: float, weeks: int = SIMULATION_WEEKS,
                               seed: int = 2024) -> Dict[str, Dict[str, object]]:
    """Build order-volume fluctuation curves for weekdays, weekends and holidays.

    A deterministic daily order series is simulated from the base daily orders,
    the weekly pattern, holiday uplifts and small noise. It is decomposed with
    STL, and the components are averaged per period type.
    """
    base = max(0.0, float(base_daily_orders))
    dates = pd.date_range(pd.Timestamp(SIMULATION_START), periods=weeks * 7, freq="D")
    mean_pattern = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)
    holidays = {h for h in HOLIDAY_OFFSETS if 0 <= h < len(dates)}
    rng = random.Random(seed)

    series: List[float] = []
    for i, day in enumerate(dates):
        multiplier = WEEKDAY_PATTERN[day.dayofweek] / mean_pattern
        if i in holidays:
            multiplier *= HOLIDAY_MULTIPLIER
        noise = 1.0 + rng.gauss(0.0, NOISE_SD)
        series.append(max(0.0, base * multiplier * noise))

    parts = stl_decompose(series, period=7)
    groups: Dict[str, List[int]] = {"weekday": [], "weekend": [], "holiday": []}
    for i, day in enumerate(dates):
        if i in holidays:
            groups["holiday"].append(i)
        elif day.dayofweek >= 5:
            groups["weekend"].append(i)
        else:
            groups["weekday"].append(i)

    curves: Dict[str, Dict[str, object]] = {}
    for period_type, idxs in groups.items():
        if not idxs:
            curves[period_type] = {
                "periodType": period_type,
                "trendComponent": 0.0,
                "seasonalComponent": 0.0,
                "residualComponent": 0.0,
                "expectedOrders": 0.0,
                "sampleDays": 0,
            }
            continue
        m = len(idxs)
        trend_mean = sum(parts["trend"][i] for i in idxs) / m
        seasonal_mean = sum(parts["seasonal"][i] for i in idxs) / m
        residual_mean = sum(parts["residual"][i] for i in idxs) / m
        curves[period_type] = {
            "periodType": period_type,
            "trendComponent": trend_mean,
            "seasonalComponent": seasonal_mean,
            "residualComponent": residual_mean,
            "expectedOrders": trend_mean + seasonal_mean,
            "sampleDays": m,
        }
    return curves
