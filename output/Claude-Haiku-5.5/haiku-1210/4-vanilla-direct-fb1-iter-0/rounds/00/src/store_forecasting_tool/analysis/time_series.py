"""Seasonal-trend decomposition (STL-style) implemented with the standard library.

The decomposition uses the STL inner loop: cycle-subseries smoothing, low-pass
filtering, detrending and trend smoothing, with moving-average smoothers.
"""

from __future__ import annotations

from typing import Dict, List, Sequence


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    if n == 0 or window <= 1:
        return [float(v) for v in values]
    half = window // 2
    extra = 1 if window % 2 else 0
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + extra)
        segment = values[lo:hi]
        out.append(sum(segment) / len(segment))
    return out


def stl_decompose(series: Sequence[float], period: int = 7, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    Returns a dict with keys "trend", "seasonal" and "residual", each a list
    of the same length as the input series.
    """
    y = [float(v) for v in series]
    n = len(y)
    if period < 2 or n < 2 * period:
        mean_value = sum(y) / n if n else 0.0
        return {"trend": [mean_value] * n, "seasonal": [0.0] * n, "residual": [y[i] - mean_value for i in range(n)]}

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(max(1, inner_iterations)):
        detrended = [y[i] - trend[i] for i in range(n)]

        cycle = [0.0] * n
        for k in range(period):
            indices = list(range(k, n, period))
            smoothed = _moving_average([detrended[i] for i in indices], 3)
            for j, idx in enumerate(indices):
                cycle[idx] = smoothed[j]

        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)

        seasonal = [cycle[i] - low[i] for i in range(n)]
        deseasonal = [y[i] - seasonal[i] for i in range(n)]
        trend = _moving_average(deseasonal, period)

    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
