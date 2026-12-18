"""Fixed-step fourth-order Runge-Kutta integrator shared by the compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for a time step ``dt``."""
    step = float(dt)
    if not np.isfinite(step) or step <= 0 or step > 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt!r}")
    return max(1, int(round(1.0 / step)))


def integrate_rk4(rhs, y0, days, dt, nonnegative=True):
    """Integrate ``dy/dt = rhs(y)`` and sample the state once per day.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    """
    days = int(days)
    if days < 0:
        raise ValueError("days must be non-negative")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(rhs(y), dtype=float)
            k2 = np.asarray(rhs(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(rhs(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(rhs(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    return out
