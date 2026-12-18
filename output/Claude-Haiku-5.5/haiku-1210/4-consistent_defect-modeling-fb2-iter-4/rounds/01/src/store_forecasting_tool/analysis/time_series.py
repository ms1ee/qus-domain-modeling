"""STL-style time series decomposition for weekly order volume fluctuation.

Pure-Python additive decomposition (trend via a centered rolling mean, seasonal
via position means of the detrended series), iterated like STL's inner loop.
Only pandas is used for the rolling trend estimate.
"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd

WEEK_PERIOD = 7
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Typical chain-restaurant weekly shape (Mon..Sun), normalized internally.
SYNTHETIC_WEEKLY_PATTERN = [0.90, 0.92, 0.95, 1.00, 1.08, 1.22, 1.18]
HISTORY_WEEKS = 8
GROWTH_PER_DAY = 0.001
HOLIDAY_UPLIFT = 1.20
DECOMPOSITION_METHOD = "STL-style additive decomposition (period=7, pandas rolling trend)"


def stl_decompose(values: List[float], period: int = WEEK_PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal (per position) and residual parts."""
    observed = [float(v) for v in values]
    n = len(observed)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    seasonal_obs = [0.0] * n
    seasonal_pos = [0.0] * period
    trend = [0.0] * n
    for _ in range(iterations):
        deseasonalized = pd.Series([observed[i] - seasonal_obs[i] for i in range(n)], dtype=float)
        trend_series = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        trend = [float(x) for x in trend_series]
        detrended = [observed[i] - trend[i] for i in range(n)]
        pos_means = []
        for k in range(period):
            members = detrended[k::period]
            pos_means.append(sum(members) / len(members))
        center = sum(pos_means) / period
        seasonal_pos = [m - center for m in pos_means]
        seasonal_obs = [seasonal_pos[i % period] for i in range(n)]

    residual = [observed[i] - trend[i] - seasonal_obs[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal_pos, "residual": residual}


def build_fluctuation_curves(avg_daily_orders: float) -> Dict[str, object]:
    """Build weekday / weekend / holiday order fluctuation curves.

    A synthetic multi-week history around the predicted average is decomposed with
    STL-style decomposition; the seasonal component gives day-of-week factors that
    are applied to the average daily order volume.
    """
    avg = float(avg_daily_orders)
    pattern_mean = sum(SYNTHETIC_WEEKLY_PATTERN) / len(SYNTHETIC_WEEKLY_PATTERN)
    pattern = [p / pattern_mean for p in SYNTHETIC_WEEKLY_PATTERN]

    n = HISTORY_WEEKS * WEEK_PERIOD
    mid = (n - 1) / 2.0
    history = [avg * pattern[t % WEEK_PERIOD] * (1.0 + GROWTH_PER_DAY * (t - mid)) for t in range(n)]

    decomposition = stl_decompose(history)
    level = sum(history) / n
    if level > 0:
        factors = [1.0 + s / level for s in decomposition["seasonal"]]
    else:
        factors = [1.0] * WEEK_PERIOD

    weekday = {DAY_NAMES[i]: round(avg * factors[i], 2) for i in range(5)}
    weekend = {DAY_NAMES[i]: round(avg * factors[i], 2) for i in (5, 6)}
    holiday = {
        f"Holiday D{j + 1} ({DAY_NAMES[d]} profile)": round(avg * factors[d] * HOLIDAY_UPLIFT, 2)
        for j, d in enumerate((5, 6, 0))
    }
    return {
        "decomposition_method": DECOMPOSITION_METHOD,
        "seasonal_factors": {DAY_NAMES[i]: round(factors[i], 4) for i in range(WEEK_PERIOD)},
        "curves": {"weekday": weekday, "weekend": weekend, "holiday": holiday},
    }
