"""Daily order volume curves and STL-style time series decomposition.

The decomposition follows the STL idea (trend, seasonal and residual
components estimated iteratively with smoothing) using pandas only. The
seasonal period is one week, so weekday, weekend and holiday fluctuation
patterns are captured.
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

import pandas as pd

SIMULATION_DAYS = 56
WEEK_PERIOD = 7
HOLIDAY_DAY_INDEXES = frozenset({10, 11, 12, 45})
PERIOD_TYPES = ("weekday", "weekend", "holiday")
PERIOD_MULTIPLIERS = {"weekday": 1.0, "weekend": 1.25, "holiday": 1.5}
NOISE_AMPLITUDE = 0.03
NOISE_CYCLE = 9


def classify_period(day_index: int) -> str:
    """Classify a simulated day (day 0 is a Monday) as holiday, weekend or weekday."""
    if day_index in HOLIDAY_DAY_INDEXES:
        return "holiday"
    return "weekend" if day_index % WEEK_PERIOD in (5, 6) else "weekday"


def build_daily_series(base_level: float, days: int = SIMULATION_DAYS) -> Tuple[List[float], List[str]]:
    """Build a daily order volume series whose mean equals base_level.

    Returns (values, period labels).
    """
    labels = [classify_period(i) for i in range(days)]
    raw = [PERIOD_MULTIPLIERS[label] for label in labels]
    mean_raw = sum(raw) / days
    values = []
    for i, multiplier in enumerate(raw):
        noise = 1.0 + NOISE_AMPLITUDE * math.sin(2.0 * math.pi * i / NOISE_CYCLE)
        values.append(base_level * (multiplier / mean_raw) * noise)

    mean_value = sum(values) / days
    if mean_value > 0:
        values = [value * base_level / mean_value for value in values]
    return values, labels


def stl_decompose(values: Sequence[float], period: int = WEEK_PERIOD, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components (STL-style)."""
    y = pd.Series([float(v) for v in values], dtype=float)
    n = len(y)
    seasonal = pd.Series(0.0, index=y.index)
    window = 2 * period + 1
    trend = pd.Series(float(y.mean()) if n else 0.0, index=y.index)

    for _ in range(max(1, inner_iterations)):
        deseasonalised = y - seasonal
        trend = deseasonalised.rolling(window, center=True, min_periods=1).mean()
        cycle = y - trend
        phase_means = []
        for k in range(period):
            phase_values = cycle.iloc[k::period]
            phase_means.append(float(phase_values.mean()) if len(phase_values) else 0.0)
        centre = sum(phase_means) / period
        phase_means = [value - centre for value in phase_means]
        seasonal = pd.Series([phase_means[i % period] for i in range(n)], index=y.index)

    residual = y - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "residual": [float(v) for v in residual.tolist()],
    }


def average_by_period(values: Sequence[float], labels: Sequence[str]) -> Dict[str, float]:
    """Average the values for each period type (weekday, weekend, holiday)."""
    averages: Dict[str, float] = {}
    for period in PERIOD_TYPES:
        selected = [value for value, label in zip(values, labels) if label == period]
        averages[period] = float(sum(selected) / len(selected)) if selected else 0.0
    return averages
