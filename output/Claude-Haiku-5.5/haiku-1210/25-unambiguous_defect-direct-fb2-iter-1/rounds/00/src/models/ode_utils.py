"""Fixed-step fourth-order Runge-Kutta integrator shared by compartment models."""

from __future__ import annotations

from typing import Callable

import numpy as np

from validation import check_days, check_dt


def steps_per_day(dt: float) -> int:
    """Number of integrator sub-steps needed per day for step size ``dt``."""
    dt = check_dt(dt)
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs: Callable[[np.ndarray], np.ndarray], y0, days, dt: float = 1.0) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` and return daily samples.

    Returns an array of shape ``(days + 1, n_states)`` where row ``d`` holds the
    state at day ``d``. Negative values produced by numerical error are clipped
    to zero to keep compartments physical.
    """
    days = check_days(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")

    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
