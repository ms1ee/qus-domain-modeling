"""Time series decomposition (simplified STL) for weekly order fluctuation.

The reference demand history is generated deterministically from a weekly
profile so that the fluctuation curves are reproducible. The series is then
decomposed into trend, seasonal and remainder components with a
moving-average based STL procedure with robust (bisquare) re-weighting.
"""

from __future__ import annotations

import random
from typing import Dict, List

import pandas as pd

DAY_LABELS: List[str] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
REFERENCE_WEEKLY_PROFILE = (0.88, 0.90, 0.94, 1.00, 1.18, 1.36, 1.28)


def generate_reference_history(weeks: int = 8, seed: int = 2024,
                               base_level: float = 100.0) -> pd.Series:
    """Build a deterministic daily demand history with weekday/weekend pattern."""
    rng = random.Random(seed)
    dates = pd.date_range(start="2024-01-01", periods=weeks * 7, freq="D")
    values = []
    for i, day in enumerate(dates):
        trend = 1.0 + 0.002 * i
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(base_level * trend * REFERENCE_WEEKLY_PROFILE[day.dayofweek] * noise)
    return pd.Series(values, index=dates, name="orders")


def _bisquare_weights(residuals: List[float]) -> List[float]:
    abs_sorted = sorted(abs(r) for r in residuals)
    n = len(abs_sorted)
    median = abs_sorted[n // 2] if n % 2 == 1 else (abs_sorted[n // 2 - 1] + abs_sorted[n // 2]) / 2
    if median <= 0:
        return [1.0] * n
    cutoff = 6.0 * median
    return [(1 - (r / cutoff) ** 2) ** 2 if abs(r) < cutoff else 0.0 for r in residuals]


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> Dict[str, pd.Series]:
    """Simplified STL decomposition returning trend, seasonal and resid series."""
    y = series.astype(float)
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series is too short for the requested period")

    positions = [i % period for i in range(n)]
    seasonal = pd.Series(0.0, index=y.index)
    weights = [1.0] * n
    trend = y.copy()
    resid = y * 0.0

    for _ in range(iterations):
        deseasoned = y - seasonal
        trend = deseasoned.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=3, center=True, min_periods=1).mean()
        detrended = (y - trend).tolist()

        sums = [0.0] * period
        wsum = [0.0] * period
        for i, (value, weight) in enumerate(zip(detrended, weights)):
            sums[positions[i]] += weight * value
            wsum[positions[i]] += weight
        cycle = [sums[k] / wsum[k] if wsum[k] > 0 else 0.0 for k in range(period)]
        mean_cycle = sum(cycle) / period
        cycle = [c - mean_cycle for c in cycle]

        seasonal = pd.Series([cycle[p] for p in positions], index=y.index)
        resid = y - trend - seasonal
        weights = _bisquare_weights(resid.tolist())

    return {"trend": trend, "seasonal": seasonal, "resid": resid}


def build_weekly_fluctuation(holiday_uplift: float = 1.10, weeks: int = 8) -> dict:
    """Derive relative order multipliers for weekdays, weekends and holidays.

    Returns a dict with ``day_labels``, ``daily_multipliers`` (mean 1.0 over the
    week), ``weekday``, ``weekend`` and ``holiday`` multipliers.
    """
    series = generate_reference_history(weeks=weeks)
    parts = stl_decompose(series)
    level = float(series.mean())
    dow = series.index.dayofweek.tolist()
    seasonal_values = parts["seasonal"].tolist()

    sums = [0.0] * 7
    counts = [0] * 7
    for day, value in zip(dow, seasonal_values):
        sums[day] += value
        counts[day] += 1
    mults = [(level + sums[d] / counts[d]) / level for d in range(7)]
    average = sum(mults) / 7.0
    mults = [m / average for m in mults]

    weekday = sum(mults[:5]) / 5.0
    weekend = sum(mults[5:]) / 2.0
    holiday = weekend * holiday_uplift
    return {
        "day_labels": list(DAY_LABELS),
        "daily_multipliers": mults,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
    }
