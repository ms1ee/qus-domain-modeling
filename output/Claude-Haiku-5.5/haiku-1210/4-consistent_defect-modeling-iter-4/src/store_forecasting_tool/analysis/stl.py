"""Pure-Python STL-style time series decomposition.

Implements the classic STL loop (inner iterations of cycle-subseries smoothing,
low-pass filtering, and deseasonalised trend smoothing) using only the standard
library, so that no statistics package is required.
"""

from __future__ import annotations

from typing import Dict, List, Optional


def _odd(window: int) -> int:
    window = max(1, int(window))
    return window if window % 2 == 1 else window + 1


def moving_average(values: List[float], window: int) -> List[float]:
    """Centred moving average; the window shrinks at the series edges."""
    window = _odd(window)
    half = window // 2
    n = len(values)
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(
    values: List[float],
    period: int = 7,
    seasonal_window: int = 5,
    trend_window: Optional[int] = None,
    inner_iterations: int = 2,
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and remainder components.

    Returns a dict with keys ``trend``, ``seasonal`` and ``remainder``, each a
    list the same length as ``values``; ``values == trend + seasonal + remainder``.
    """
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")

    tw = _odd(trend_window if trend_window else period)
    sw = _odd(seasonal_window)

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        detrended = [y[i] - trend[i] for i in range(n)]

        # Step 1: smooth each cycle-subseries to obtain the raw seasonal component.
        cycle = [0.0] * n
        for phase in range(period):
            idx = list(range(phase, n, period))
            smoothed = moving_average([detrended[i] for i in idx], sw)
            for pos, i in enumerate(idx):
                cycle[i] = smoothed[pos]

        # Step 2: low-pass filter the cycle component and remove it.
        low = moving_average(moving_average(moving_average(cycle, period), period), 3)
        seasonal = [cycle[i] - low[i] for i in range(n)]

        # Step 3: smooth the deseasonalised series to obtain the trend.
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = moving_average(deseasonalized, tw)

    remainder = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}
