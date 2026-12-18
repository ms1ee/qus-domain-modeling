"""Shared numerical utilities for the compartmental models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of equal integration sub-steps per day for step ``dt``."""
    dt = float(dt)
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with classical RK4 and return daily samples.

    Parameters
    ----------
    deriv : callable
        Maps a state vector (numpy array) to its time derivative.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Integration step in days (rounded to 1/k days).

    Returns
    -------
    numpy.ndarray of shape (days + 1, len(y0)); row k holds the state on day k.
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if not np.all(np.isfinite(y)):
                raise FloatingPointError("numerical instability: non-finite state encountered")
            # Compartments are counts; clip tiny negative round-off to zero.
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
