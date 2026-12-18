"""Fixed-step fourth-order Runge-Kutta integrator shared by the compartmental models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for a step size dt (in days)."""
    if not 0 < dt <= 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(y) and sample the state at every integer day.

    Returns an array of shape (days + 1, n_states); row 0 holds y0.
    Negative values caused by round-off are clipped to zero.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
