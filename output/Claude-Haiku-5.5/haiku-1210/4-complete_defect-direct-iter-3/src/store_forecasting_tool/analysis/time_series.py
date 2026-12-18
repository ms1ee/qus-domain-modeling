"""STL-style seasonal decomposition and order fluctuation curves.

The decomposition is a pure pandas/numpy implementation of the STL idea:
iterated trend extraction (centered moving average) and seasonal extraction
(per-position means of the detrended series), with the remainder as residual.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

SEASON_PERIOD = 7
DOW_PATTERN = (0.92, 0.90, 0.92, 0.98, 1.10, 1.22, 1.16)  # Monday .. Sunday reference shape
HOLIDAY_UPLIFT = 1.30
HISTORY_DAYS = 84
HOLIDAY_CYCLE = 28
HOLIDAY_LENGTH = 3
HOLIDAY_START = 13


def stl_decompose(values, period: int = SEASON_PERIOD, inner_iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    y = pd.Series(np.asarray(values, dtype=float))
    n = len(y)
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required for decomposition")
    positions = np.arange(n) % period
    trend = y.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = (y.to_numpy() - trend.to_numpy())
        pattern = pd.Series(detrended).groupby(positions).mean().to_numpy()
        pattern = pattern - pattern.mean()
        seasonal = pattern[positions]
        deseasonalized = pd.Series(y.to_numpy() - seasonal)
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=3, center=True, min_periods=1).mean()
    trend_arr = trend.to_numpy()
    residual = y.to_numpy() - trend_arr - seasonal
    return pd.DataFrame({
        "observed": y.to_numpy(),
        "trend": trend_arr,
        "seasonal": seasonal,
        "residual": residual,
    })


def _synthetic_history():
    """Deterministic unit-level history with weekly seasonality and periodic holidays."""
    idx = np.arange(HISTORY_DAYS)
    dow = idx % 7
    holiday_mask = ((idx - HOLIDAY_START) % HOLIDAY_CYCLE) < HOLIDAY_LENGTH
    noise = 1 + 0.01 * np.sin(idx * 0.7)
    values = np.asarray(DOW_PATTERN)[dow] * noise * np.where(holiday_mask, HOLIDAY_UPLIFT, 1.0)
    return values, holiday_mask, dow


def build_fluctuation_curves(base_orders: float) -> Dict[str, object]:
    """Build order fluctuation curves for weekdays, weekends and holidays.

    The shape of the curves is estimated by STL decomposition of a synthetic
    12-week history; the level is the predicted average daily order volume.
    """
    base = max(float(base_orders), 0.0)
    values, holiday_mask, dow = _synthetic_history()
    decomp = stl_decompose(values)

    trend_mean = float(np.mean(decomp["trend"]))
    seasonal_by_dow = pd.Series(decomp["seasonal"].to_numpy()).groupby(dow).mean().to_numpy()
    factors = 1.0 + seasonal_by_dow / trend_mean
    factors = factors / factors.mean()  # average weekly factor equals 1

    ratio = (values / factors[dow]) / decomp["trend"].to_numpy()
    holiday_multiplier = float(ratio[holiday_mask].mean() / ratio[~holiday_mask].mean())

    weekly = [base * f for f in factors]
    weekday = [base * factors[d] for d in range(0, 5)]
    weekend = [base * factors[d] for d in range(5, 7)]
    holiday = [
        base * holiday_multiplier * factors[(HOLIDAY_START + i) % 7]
        for i in range(HOLIDAY_LENGTH)
    ]
    return {
        "weekly_curve": [round(v, 2) for v in weekly],
        "weekday": [round(v, 2) for v in weekday],
        "weekend": [round(v, 2) for v in weekend],
        "holiday": [round(v, 2) for v in holiday],
        "holiday_multiplier": round(holiday_multiplier, 4),
        "day_of_week_factors": [round(float(f), 4) for f in factors],
    }
