"""Fixed-step numerical integrators shared by the compartmental models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps used for one simulated day.

    The sub-step size is ``1 / steps_per_day``; it equals ``dt`` whenever ``1 / dt``
    is an integer.
    """
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt!r}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float = 1.0,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` with the classical fourth-order Runge-Kutta scheme.

    Returns an array of shape ``(days + 1, len(y0))`` sampled at integer days.
    States are clipped at zero after each sub-step to keep compartments non-negative.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state must contain finite values")
    n_days = int(days)
    if n_days < 0:
        raise ValueError("days must be non-negative")
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration diverged")
    return out
