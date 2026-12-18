"""Fixed-step RK4 integration used by the compartmental models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day."""
    if not 0 < dt <= 1:
        raise ValueError(f"incorrect time parameter: dt must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate dy/dt = rhs(y) and return states sampled at integer days.

    Returns an array of shape (days + 1, n). Negative values produced by the
    discretisation are clipped to zero so that compartments stay physical.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError(
            "numerical instability: non-finite values in the solution; reduce dt"
        )
    return out
