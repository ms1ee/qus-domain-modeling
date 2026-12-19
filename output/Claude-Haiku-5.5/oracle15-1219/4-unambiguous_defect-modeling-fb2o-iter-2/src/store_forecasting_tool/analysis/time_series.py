"""STL-style time series decomposition for order fluctuation curves."""

from __future__ import annotations

import pandas as pd

WEEKDAY_PATTERN = (0.92, 0.90, 0.93, 0.96, 1.08, 1.25, 1.14)  # Mon..Sun
PERIOD_LEVELS = {"weekday": 1.0, "weekend": 1.2, "holiday": 1.5}
PERIOD_LENGTH_DAYS = 28
SEASONAL_PERIOD = 7


def stl_decompose(values: list[float], period: int = SEASONAL_PERIOD) -> dict[str, list[float]]:
    """Additive STL-style decomposition: trend (centered moving average),
    seasonal (mean detrended value per cycle position, centered) and residual."""
    series = pd.Series([float(v) for v in values], dtype="float64")
    n = len(series)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend
    positions = pd.Series([i % period for i in range(n)], dtype="int64")
    cycle_means = detrended.groupby(positions).mean()
    cycle_means = cycle_means - cycle_means.mean()
    seasonal = positions.map(cycle_means).astype("float64")
    residual = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }


def build_fluctuation_curves(base_daily_orders: float) -> list[dict]:
    """Build fluctuation curves for weekday, weekend and holiday periods."""
    curves: list[dict] = []
    for period_type, level in PERIOD_LEVELS.items():
        series = [
            base_daily_orders * level * WEEKDAY_PATTERN[i % SEASONAL_PERIOD]
            for i in range(PERIOD_LENGTH_DAYS)
        ]
        parts = stl_decompose(series)
        curves.append(
            {
                "periodType": period_type,
                "timeSeries": [round(v, 4) for v in series],
                "seasonalComponent": [round(v, 4) for v in parts["seasonal"]],
                "trendComponent": [round(v, 4) for v in parts["trend"]],
                "residualComponent": [round(v, 4) for v in parts["residual"]],
            }
        )
    return curves


def period_average_orders(base_daily_orders: float) -> dict[str, float]:
    """Average daily orders for each period type."""
    mean_pattern = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)
    return {
        period_type: round(base_daily_orders * level * mean_pattern, 4)
        for period_type, level in PERIOD_LEVELS.items()
    }
