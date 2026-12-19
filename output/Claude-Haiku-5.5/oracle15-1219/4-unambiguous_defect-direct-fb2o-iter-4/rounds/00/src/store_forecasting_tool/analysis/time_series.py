"""STL-style time series decomposition (trend, seasonal and residual components).

This is a lightweight, standard-library implementation: the trend is extracted
with a centred moving average (one period long) and the seasonal component is
the robust (median) average of detrended values for each phase of the period.
The procedure is iterated to refine the components.
"""

from __future__ import annotations

from statistics import median
from typing import Sequence


def _centered_moving_average(values: Sequence[float], window: int) -> list[float]:
    n = len(values)
    half = window // 2
    result: list[float | None] = [None] * n
    for i in range(half, n - half):
        segment = values[i - half: i + half + 1]
        result[i] = sum(segment) / window
    valid = [i for i, v in enumerate(result) if v is not None]
    if not valid:
        mean_value = sum(values) / n if n else 0.0
        return [mean_value] * n
    first, last = valid[0], valid[-1]
    for i in range(first):
        result[i] = result[first]
    for i in range(last + 1, n):
        result[i] = result[last]
    return [float(v) for v in result]  # type: ignore[arg-type]


def decompose(values: Sequence[float], period: int = 7, iterations: int = 2) -> dict[str, list[float]]:
    """Decompose a series into trend, seasonal and residual components.

    The returned lists have the same length as ``values`` and satisfy
    ``values[i] == trend[i] + seasonal[i] + residual[i]``.
    """
    if period < 3 or period % 2 == 0:
        raise ValueError("period must be an odd integer >= 3")
    n = len(values)
    if n < 2 * period:
        raise ValueError(f"at least {2 * period} observations are required")

    data = [float(v) for v in values]
    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(max(1, iterations)):
        deseasonalised = [data[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, period)
        detrended = [data[i] - trend[i] for i in range(n)]
        phase_values = []
        for p in range(period):
            phase_values.append(median(detrended[p::period]))
        centre = sum(phase_values) / period
        phase_values = [v - centre for v in phase_values]
        seasonal = [phase_values[i % period] for i in range(n)]

    residual = [data[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}
