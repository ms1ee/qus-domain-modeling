"""Simplified STL-style seasonal-trend decomposition and time-of-day curves."""
from __future__ import annotations

import math
from typing import Dict, List

import pandas as pd

# Relative demand pattern Mon..Sun used to synthesise the baseline history.
WEEK_PATTERN = [0.85, 0.85, 0.90, 1.00, 1.15, 1.35, 1.30]
HOLIDAY_UPLIFT = 1.15
HISTORY_WEEKS = 8

# Share of daily orders by opening hour (lunch 11-13, dinner 17-20).
HOUR_WEIGHTS = {
    10: 0.04, 11: 0.08, 12: 0.14, 13: 0.10, 14: 0.05, 15: 0.03,
    16: 0.04, 17: 0.07, 18: 0.11, 19: 0.13, 20: 0.08, 21: 0.03,
}


def stl_decompose(values: List[float], period: int = 7, iterations: int = 2) -> dict:
    """Decompose a series into trend, seasonal and residual components (STL-style).

    Trend: centred moving average; seasonal: mean detrended value per position in the
    cycle (re-estimated iteratively on the de-seasonalised series); residual: remainder.
    """
    y = pd.Series([float(v) for v in values], dtype=float)
    n = len(y)
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required")
    seasonal = pd.Series([0.0] * n, dtype=float)
    trend = pd.Series([0.0] * n, dtype=float)
    pattern: List[float] = [0.0] * period
    for _ in range(iterations):
        deseasonalised = y - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = y - trend
        pattern = []
        for p in range(period):
            idx = [i for i in range(n) if i % period == p]
            pattern.append(float(detrended.iloc[idx].mean()))
        centre = sum(pattern) / period
        pattern = [m - centre for m in pattern]
        seasonal = pd.Series([pattern[i % period] for i in range(n)], dtype=float)
    residual = y - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
        "seasonal_pattern": pattern,
    }


def weekly_day_factors(history_weeks: int = HISTORY_WEEKS) -> Dict[str, object]:
    """Derive weekday / weekend / holiday multipliers relative to the weekly average."""
    n = 7 * history_weeks
    series = [WEEK_PATTERN[i % 7] * (1.0 + 0.02 * math.sin(i)) for i in range(n)]
    result = stl_decompose(series, period=7)
    level = sum(result["trend"]) / len(result["trend"])
    factors = [1.0 + s / level for s in result["seasonal_pattern"]]
    weekday = sum(factors[:5]) / 5.0
    weekend = sum(factors[5:]) / 2.0
    holiday = weekend * HOLIDAY_UPLIFT
    return {"weekday": weekday, "weekend": weekend, "holiday": holiday, "daily": factors}


def hourly_shares() -> Dict[int, float]:
    total = sum(HOUR_WEIGHTS.values())
    return {h: w / total for h, w in HOUR_WEIGHTS.items()}
