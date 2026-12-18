"""Simplified STL (seasonal-trend decomposition using LOESS-style smoothing) and
weekly order fluctuation curves for weekdays, weekends and holidays."""
from __future__ import annotations

import math
from typing import Dict, List

import pandas as pd

from ..core.constants import (
    HISTORY_WEEKS,
    HOLIDAY_MULTIPLIER,
    STL_ITERATIONS,
    STL_PERIOD,
    WEEK_NAMES,
    WEEKDAY_PATTERN,
)


def stl_decompose(series, period: int = STL_PERIOD,
                  iterations: int = STL_ITERATIONS) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components.

    The trend uses a centred moving average of one seasonal period, the seasonal
    component is the robust weighted mean of each cycle position, and the
    procedure is iterated with bisquare robustness weights (the inner/outer loop
    structure of STL, with moving-average smoothing in place of full LOESS).
    """
    y = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    window = period if period % 2 == 1 else period + 1
    weights = pd.Series(1.0, index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(float(y.mean()), index=y.index)

    for _ in range(max(1, iterations)):
        weighted_sum = (y - seasonal).mul(weights).rolling(
            window, center=True, min_periods=1).sum()
        weight_sum = weights.rolling(window, center=True, min_periods=1).sum()
        trend = weighted_sum / weight_sum.where(weight_sum > 0, 1.0)

        detrended = y - trend
        pos_means: List[float] = []
        for k in range(period):
            idx = list(range(k, n, period))
            w_total = float(sum(weights.iloc[i] for i in idx))
            if w_total > 0:
                pos_means.append(
                    float(sum(detrended.iloc[i] * weights.iloc[i] for i in idx)) / w_total)
            else:
                pos_means.append(0.0)
        center = sum(pos_means) / period
        seasonal = pd.Series([pos_means[i % period] - center for i in range(n)],
                             index=y.index)

        residual = y - trend - seasonal
        scale = float(residual.abs().median())
        if scale > 0 and not math.isnan(scale):
            u = residual / (6.0 * scale)
            weights = ((1 - u ** 2) ** 2).where(u.abs() < 1, 0.0)
        else:
            weights = pd.Series(1.0, index=y.index)

    residual = y - trend - seasonal
    return pd.DataFrame({"trend": trend, "seasonal": seasonal, "residual": residual})


def build_weekly_fluctuation(base_orders: float) -> Dict[str, object]:
    """Generate order volume fluctuation curves for weekdays, weekends and holidays.

    A deterministic history of several weeks is synthesised from the base daily
    orders, the weekly pattern and a small periodic wobble; STL decomposition is
    then applied to extract the day-of-week seasonal factors.
    """
    base = max(0.0, float(base_orders))
    days = pd.date_range("2024-01-01", periods=HISTORY_WEEKS * 7, freq="D")  # Monday start
    values = []
    for i, day in enumerate(days):
        wobble = 1.0 + 0.03 * math.sin(1.7 * i)
        values.append(base * WEEKDAY_PATTERN[day.dayofweek] * wobble)
    series = pd.Series(values, index=days)

    if base <= 0:
        factors = [1.0] * 7
    else:
        decomposed = stl_decompose(series.reset_index(drop=True))
        decomposed.index = days
        level = float(series.mean())
        seasonal_by_dow = decomposed["seasonal"].groupby(decomposed.index.dayofweek).mean()
        raw = [(level + float(seasonal_by_dow.loc[d])) / level for d in range(7)]
        total = sum(raw)
        factors = [r * 7.0 / total for r in raw]

    weekday_factor = sum(factors[:5]) / 5.0
    weekend_factor = sum(factors[5:]) / 2.0
    return {
        "weekly_factors": {WEEK_NAMES[i]: round(factors[i], 4) for i in range(7)},
        "fluctuation_curve": [round(base * f, 4) for f in factors],
        "period_volumes": {
            "weekday": round(base * weekday_factor, 4),
            "weekend": round(base * weekend_factor, 4),
            "holiday": round(base * HOLIDAY_MULTIPLIER, 4),
        },
    }
