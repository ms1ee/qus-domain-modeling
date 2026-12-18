"""Shared fixed-step numerical integrator for compartmental models."""

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day for step size dt."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt=1.0):
    """Integrate dy/dt = deriv(y) with classical RK4 and record daily values.

    The sub-step is h = 1 / round(1/dt) days, so dt=1.0 means one step per day.
    Returns an array of shape (days + 1, len(y0)); row k is the state on day k.
    Compartments are clipped at zero to guard against tiny negative overshoots.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.zeros((int(days) + 1, y.size))
    out[0] = y
    for day in range(int(days)):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
