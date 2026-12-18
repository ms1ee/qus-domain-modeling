"""STL-style time series decomposition for fluctuation curves.

The decomposition follows the STL idea (trend + seasonal + residual) using an
iterative centred moving-average trend and a cycle-position seasonal estimate.
"""

from __future__ import annotations

import math
from typing import Dict, List

import pandas as pd

STL_ITERATIONS = 3
SERIES_LENGTH = 28

PERIOD_PATTERNS: Dict[str, List[float]] = {
    "weekday": [0.92, 0.95, 0.97, 1.00, 1.06],
    "weekend": [1.22, 1.30],
    "holiday": [1.45, 1.38, 1.30],
}


def _round_list(values: List[float]) -> List[float]:
    return [round(float(v), 2) for v in values]


def stl_decompose(values: List[float], period: int) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    observed = [float(v) for v in values]
    n = len(observed)
    if period < 2:
        raise ValueError("period must be at least 2.")
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods.")

    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(STL_ITERATIONS):
        deseasonalised = pd.Series(
            [observed[i] - seasonal[i] for i in range(n)], dtype=float
        )
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean().tolist()
        detrended = [observed[i] - trend[i] for i in range(n)]

        cycle: List[float] = []
        for k in range(period):
            members = detrended[k::period]
            cycle.append(sum(members) / len(members))
        centre = sum(cycle) / period
        cycle = [c - centre for c in cycle]
        seasonal = [cycle[i % period] for i in range(n)]

    residual = [observed[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def generate_fluctuation_curves(base_daily_orders: float) -> Dict[str, Dict[str, object]]:
    """Generate weekday, weekend and holiday order fluctuation curves."""
    curves: Dict[str, Dict[str, object]] = {}
    for period_type, pattern in PERIOD_PATTERNS.items():
        period = len(pattern)
        observed: List[float] = []
        for i in range(SERIES_LENGTH):
            wave = 1.0 + 0.03 * math.sin(i * 0.9)
            observed.append(float(base_daily_orders) * pattern[i % period] * wave)
        parts = stl_decompose(observed, period)
        curves[period_type] = {
            "period_type": period_type,
            "period": period,
            "values": _round_list(observed),
            "trend": _round_list(parts["trend"]),
            "seasonal": _round_list(parts["seasonal"]),
            "residual": _round_list(parts["residual"]),
        }
    return curves
