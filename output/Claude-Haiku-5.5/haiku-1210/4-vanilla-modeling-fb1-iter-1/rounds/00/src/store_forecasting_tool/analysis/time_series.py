"""STL-style time series decomposition producing weekday, weekend and holiday volume curves."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import HOLIDAY_DAY_MULTIPLIERS

HISTORY_WEEKS = 8
PERIOD = 7
WEEKDAY_PATTERN = np.array([0.92, 0.94, 0.96, 1.00, 1.12, 1.25, 1.18])  # Mon..Sun
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
WEEKEND_LABELS = ["Sat", "Sun"]
HOLIDAY_LABELS = ["Holiday day 1", "Holiday day 2", "Holiday day 3"]
DECOMPOSITION_METHOD = "STL (simplified, period=7)"


def generate_synthetic_history(level: float = 100.0, weeks: int = HISTORY_WEEKS, seed: int = 2024) -> pd.Series:
    """Build a deterministic daily order history with weekly seasonality, trend and noise."""
    rng = np.random.default_rng(seed)
    n = weeks * PERIOD
    dow = np.arange(n) % PERIOD
    growth = np.linspace(0.97, 1.03, n)
    noise = rng.normal(0.0, 0.03, n)
    values = level * WEEKDAY_PATTERN[dow] * growth * (1.0 + noise)
    index = pd.date_range("2024-01-01", periods=n, freq="D")  # 2024-01-01 is a Monday
    return pd.Series(values, index=index, name="orders")


def stl_decompose(values, period: int = PERIOD, iterations: int = 3) -> dict[str, np.ndarray]:
    """Decompose a series into trend, seasonal and residual components (STL-style, iterative)."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    positions = np.arange(n) % period
    for _ in range(iterations):
        detrended = y - trend
        cycle = np.zeros(period)
        for k in range(period):
            cycle[k] = detrended[k::period].mean()
        cycle -= cycle.mean()
        seasonal = cycle[positions]
        deseasonalised = y - seasonal
        trend = (
            pd.Series(deseasonalised)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_volume_curves(predicted_daily_orders: float) -> list[dict]:
    """Create weekday, weekend and holiday order volume curves scaled to the predicted daily orders."""
    base = max(float(predicted_daily_orders), 0.0)
    history = generate_synthetic_history()
    y = history.to_numpy()
    trend = stl_decompose(y)["trend"]
    safe_trend = np.where(trend > 1e-9, trend, 1.0)
    ratio = y / safe_trend
    dow = history.index.dayofweek.to_numpy()
    factors = np.array([ratio[dow == d].mean() for d in range(PERIOD)])
    factors = factors / factors.mean()

    weekday = base * factors[:5]
    weekend = base * factors[5:7]
    holiday = base * np.array(HOLIDAY_DAY_MULTIPLIERS, dtype=float)

    def curve(period_type: str, values: np.ndarray, labels: list[str]) -> dict:
        return {
            "periodType": period_type,
            "decompositionMethod": DECOMPOSITION_METHOD,
            "labels": labels,
            "values": [round(float(v), 2) for v in values],
        }

    return [
        curve("weekday", weekday, WEEKDAY_LABELS),
        curve("weekend", weekend, WEEKEND_LABELS),
        curve("holiday", holiday, HOLIDAY_LABELS),
    ]
