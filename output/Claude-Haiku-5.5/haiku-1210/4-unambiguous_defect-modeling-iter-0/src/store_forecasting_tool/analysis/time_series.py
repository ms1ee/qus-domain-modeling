"""STL-style seasonal-trend decomposition and period volume curves."""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd

HOLIDAY_UPLIFT = 1.35
# Relative daily demand profile Monday..Sunday used to synthesise the weekly curve.
WEEKDAY_PROFILE = (1.0, 1.0, 1.0, 1.0, 1.1, 1.25, 1.2)


def stl_decompose(values: Sequence[float], period: int = 7, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Implements the STL-style iterative scheme: cycle-subseries averaging for the
    seasonal component and a centred moving average (applied twice) for the trend.
    """
    series = pd.Series([float(v) for v in values], dtype="float64")
    n = len(series)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full seasonal cycles are required")

    positions = [i % period for i in range(n)]
    trend = pd.Series([0.0] * n, dtype="float64")
    seasonal = pd.Series([0.0] * n, dtype="float64")

    for _ in range(max(1, iterations)):
        detrended = series - trend
        means = detrended.groupby(positions).mean().to_dict()
        cycle_values = [float(means[p]) for p in range(period)]
        center = sum(cycle_values) / period
        seasonal = pd.Series([float(means[p]) - center for p in positions], dtype="float64")
        deseasonal = series - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=2, center=True, min_periods=1).mean()

    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend],
        "seasonal": [float(v) for v in seasonal],
        "residual": [float(v) for v in residual],
        "period": [period],
    }


def build_period_volumes(
    base_daily_orders: float,
    weeks: int = 4,
    holiday_uplift: float = HOLIDAY_UPLIFT,
) -> List[Dict[str, float]]:
    """Generate weekday, weekend and holiday order volume curves.

    A synthetic multi-week history is built from the base daily order volume and
    the weekday profile, decomposed with STL, and the fitted values are aggregated
    per period type.
    """
    base = max(float(base_daily_orders), 0.0)
    history = [base * WEEKDAY_PROFILE[i % 7] for i in range(7 * weeks)]
    decomposition = stl_decompose(history, period=7)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]

    weekday_vals = [v for i, v in enumerate(fitted) if i % 7 < 5]
    weekend_vals = [v for i, v in enumerate(fitted) if i % 7 >= 5]
    weekday = sum(weekday_vals) / len(weekday_vals)
    weekend = sum(weekend_vals) / len(weekend_vals)
    holiday = (sum(fitted) / len(fitted)) * holiday_uplift

    volumes = [
        ("weekday", weekday),
        ("weekend", weekend),
        ("holiday", holiday),
    ]
    result: List[Dict[str, float]] = []
    for period_type, volume in volumes:
        rate = (volume - base) / base if base > 0 else 0.0
        result.append(
            {
                "period_type": period_type,
                "order_volume": round(volume, 4),
                "fluctuation_rate": round(rate, 4),
            }
        )
    return result
