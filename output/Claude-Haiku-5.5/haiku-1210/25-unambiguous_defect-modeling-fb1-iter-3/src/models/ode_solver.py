"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps per day for nominal step size ``dt``."""
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(y)`` from day 0 to day ``days``.

    The state is sampled once per day.  The effective step is
    ``1 / steps_per_day(dt)`` days.

    Returns an array of shape ``(days + 1, len(y0))``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    return out
