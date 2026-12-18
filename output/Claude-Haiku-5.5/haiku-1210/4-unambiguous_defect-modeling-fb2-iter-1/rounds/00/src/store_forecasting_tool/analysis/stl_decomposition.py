"""STL-style seasonal-trend decomposition built on pandas.

This is a lightweight implementation of the STL idea: an iterative inner loop
that alternates between estimating the seasonal component (cycle-subseries
means) and the trend component (centered moving average of the deseasonalised
series). It avoids third-party statistics packages.
"""

from __future__ import annotations

from typing import Optional, Sequence

import pandas as pd


def stl_decompose(
    series: Sequence[float] | pd.Series,
    period: int = 7,
    trend_window: Optional[int] = None,
    inner_iterations: int = 3,
) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and residual components."""
    if period < 2:
        raise ValueError("period must be at least 2")
    values = pd.Series(series, dtype=float)
    n = len(values)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")

    window = trend_window or (4 * period + 1)
    if window % 2 == 0:
        window += 1

    positions = [index % period for index in range(n)]
    observed = values.tolist()
    trend = values.rolling(period, center=True, min_periods=1).mean()
    seasonal_values = [0.0] * n

    for _ in range(max(1, inner_iterations)):
        trend_list = trend.tolist()
        sums = [0.0] * period
        counts = [0] * period
        for index in range(n):
            position = positions[index]
            sums[position] += observed[index] - trend_list[index]
            counts[position] += 1
        cycle = [sums[k] / counts[k] if counts[k] else 0.0 for k in range(period)]
        cycle_mean = sum(cycle) / period
        cycle = [value - cycle_mean for value in cycle]
        seasonal_values = [cycle[position] for position in positions]
        seasonal = pd.Series(seasonal_values, index=values.index, dtype=float)
        deseasonal = values - seasonal
        trend = deseasonal.rolling(window, center=True, min_periods=1).mean()

    seasonal = pd.Series(seasonal_values, index=values.index, dtype=float)
    residual = values - trend - seasonal
    return pd.DataFrame(
        {
            "observed": values,
            "trend": trend,
            "seasonal": seasonal,
            "residual": residual,
        }
    )
