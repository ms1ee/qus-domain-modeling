"""STL-style time series decomposition and order volume fluctuation curves."""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

import pandas as pd

WEEK_PROFILE = (0.92, 0.90, 0.94, 1.00, 1.12, 1.22, 1.10)  # Monday .. Sunday
HOLIDAY_UPLIFT = 1.35
HOLIDAY_DAYS = (14, 15, 16)  # indices within the 4-week horizon
HORIZON_DAYS = 28
SEASONAL_PERIOD = 7


def stl_decompose(values: Sequence[float], period: int = SEASONAL_PERIOD) -> Dict[str, List[float]]:
    """Additive STL-style decomposition into trend, seasonal and residual components.

    Trend is a centered moving average over one seasonal period; the seasonal
    component is the mean detrended value per position in the cycle (centered
    to zero mean); the residual is what remains.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n == 0:
        return {"trend": [], "seasonal": [], "residual": []}
    period = max(1, int(period))

    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend
    positions = [i % period for i in range(n)]
    seasonal_means = detrended.groupby(positions).mean()
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = pd.Series([float(seasonal_means.get(p, 0.0)) for p in positions], dtype=float)
    residual = series - trend - seasonal

    return {
        "trend": [round(float(v), 4) for v in trend.tolist()],
        "seasonal": [round(float(v), 4) for v in seasonal.tolist()],
        "residual": [round(float(v), 4) for v in residual.tolist()],
    }


def build_volume_curves(base_daily_orders: float) -> List[Dict[str, Any]]:
    """Build order volume fluctuation curves for weekday, weekend and holiday periods."""
    base = float(base_daily_orders)
    values: List[float] = []
    labels: List[str] = []
    for day in range(HORIZON_DAYS):
        weekday_index = day % 7
        is_holiday = day in HOLIDAY_DAYS
        factor = WEEK_PROFILE[weekday_index] * (HOLIDAY_UPLIFT if is_holiday else 1.0)
        values.append(base * factor)
        if is_holiday:
            labels.append("holiday")
        elif weekday_index >= 5:
            labels.append("weekend")
        else:
            labels.append("weekday")

    decomposition = stl_decompose(values, SEASONAL_PERIOD)

    curves: List[Dict[str, Any]] = []
    for period_type in ("weekday", "weekend", "holiday"):
        idx = [i for i, label in enumerate(labels) if label == period_type]
        average = sum(values[i] for i in idx) / len(idx) if idx else 0.0
        curves.append(
            {
                "period_type": period_type,
                "values": [round(values[i], 4) for i in idx],
                "trend": [decomposition["trend"][i] for i in idx],
                "seasonal": [decomposition["seasonal"][i] for i in idx],
                "residual": [decomposition["residual"][i] for i in idx],
                "average_orders": round(average, 4),
            }
        )
    return curves
