"""Simplified STL (Seasonal-Trend decomposition) implemented with pandas.

The decomposition follows the STL structure: an iterated inner loop that
extracts a seasonal component from cycle-subseries means and a trend component
from centred moving averages.  Robust re-weighting is omitted for simplicity.
"""

from __future__ import annotations

import pandas as pd


def stl_decompose(values, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into observed, trend, seasonal and remainder parts.

    Parameters
    ----------
    values:
        A sequence or ``pd.Series`` of numeric values.  Its index is preserved.
    period:
        Length of the seasonal cycle (7 for weekly seasonality).
    iterations:
        Number of inner-loop iterations.

    Returns
    -------
    pd.DataFrame with columns ``observed``, ``trend``, ``seasonal``, ``remainder``.
    """
    if period < 2:
        raise ValueError("period must be at least 2")

    raw = pd.Series(values, dtype=float)
    index = raw.index
    y = raw.reset_index(drop=True)
    n = len(y)
    if n < 2 * period:
        raise ValueError("at least two full seasonal cycles are required for decomposition")

    positions = pd.Series([i % period for i in range(n)], dtype=int)
    trend_window = 2 * period + 1
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(float(y.mean()), index=y.index)

    for _ in range(iterations):
        # Trend: two successive centred moving averages on the deseasonalised series
        deseasonal = y - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=trend_window, center=True, min_periods=1).mean()

        # Seasonal: mean of detrended values per cycle position, centred to zero
        detrended = y - trend
        cycle = detrended.groupby(positions).mean()
        cycle = cycle - cycle.mean()
        seasonal = positions.map(cycle).astype(float)

    remainder = y - trend - seasonal
    result = pd.DataFrame(
        {
            "observed": y.values,
            "trend": trend.values,
            "seasonal": seasonal.values,
            "remainder": remainder.values,
        },
        index=index,
    )
    return result
