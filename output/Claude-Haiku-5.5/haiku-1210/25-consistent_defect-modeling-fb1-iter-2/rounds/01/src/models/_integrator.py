"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per unit time.

    The effective step is 1 / steps_per_day(dt), which equals dt when 1/dt is
    an integer.  dt must satisfy 0 < dt <= 1.
    """
    if not (0.0 < dt <= 1.0):
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivatives, y0, days, dt):
    """Integrate an autonomous ODE system and sample it once per unit time.

    Parameters
    ----------
    derivatives : callable
        Function f(y) returning dy/dt as a numpy array.
    y0 : sequence of float
        Initial state at time 0.
    days : int
        Number of unit-time intervals.
    dt : float
        Requested time step (0 < dt <= 1).

    Returns
    -------
    numpy.ndarray of shape (days + 1, len(y0)).
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = derivatives(y)
            k2 = derivatives(y + 0.5 * h * k1)
            k3 = derivatives(y + 0.5 * h * k2)
            k4 = derivatives(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    return out
