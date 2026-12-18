"""Fixed-step Runge-Kutta 4 integrator used by the compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration steps per simulated day."""
    return int(round(1.0 / dt))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(t, y) over ``days`` days with step ``dt``.

    Returns an array of shape (days + 1, len(y0)) holding the state at every
    integer day from day 0 to day ``days``. Tiny negative values caused by
    round-off are clipped to zero so that compartments stay non-negative.
    """
    spd = steps_per_day(dt)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    h = float(dt)
    t = 0.0
    for day in range(1, int(days) + 1):
        for _ in range(spd):
            k1 = np.asarray(deriv(t, y), dtype=float)
            k2 = np.asarray(deriv(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
            k3 = np.asarray(deriv(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
            k4 = np.asarray(deriv(t + h, y + h * k3), dtype=float)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    return out
