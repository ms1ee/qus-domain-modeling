"""STL-style time series decomposition and demand curve generation."""
from __future__ import annotations

import math
from typing import Dict, List, Sequence

import pandas as pd

TIME_PERIOD_TYPES = ("weekday", "weekend", "holiday")
WEEK_PATTERN = (0.90, 0.92, 0.94, 0.95, 1.00, 1.18, 1.20)  # Monday .. Sunday
TYPE_FACTORS = {"weekday": 1.0, "weekend": 1.12, "holiday": 1.35}
SEASONAL_PERIODS = {"weekday": 5, "weekend": 2, "holiday": 7}
WEEKS_OF_HISTORY = 4


def stl_decompose(values: Sequence[float], period: int, iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    The procedure follows the backfitting idea of STL: the trend is a centred
    moving average of the de-seasonalised series, the seasonal component is the
    mean detrended value per position in the cycle, and the process is repeated.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n == 0:
        return {"trend": [], "seasonal": [], "residual": []}
    period = max(2, min(int(period), max(2, n // 2)))
    positions = pd.Series([i % period for i in range(n)], index=series.index)

    seasonal = pd.Series([0.0] * n, index=series.index, dtype=float)
    trend = series.copy()
    for _ in range(iterations):
        deseasonal = series - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        profile = detrended.groupby(positions).mean()
        seasonal = pd.Series([float(profile.loc[p]) for p in positions.tolist()],
                             index=series.index, dtype=float)
        seasonal = seasonal - seasonal.mean()
    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }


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
