"""Fixed-step Runge-Kutta 4 integrator shared by the compartment models."""

import math

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps per day so that the step is <= dt."""
    if dt <= 0:
        raise ValueError(f"time step dt must be positive, got {dt}")
    return max(1, int(math.ceil(1.0 / dt - 1e-9)))


def rk4_integrate(rhs, y0, days, dt, project=None):
    """Integrate ``dy/dt = rhs(y)`` from day 0 to ``days``.

    ``project`` is an optional function applied to the state after every
    sub-step (for example to keep compartments non-negative).

    Returns an array of shape (days + 1, len(y0)) holding the state at each
    integer day (day 0 is the initial state).
    """
    y = np.asarray(y0, dtype=float).copy()
    if project is not None:
        y = project(y)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if project is not None:
                y = project(y)
        out[day] = y
    return out
