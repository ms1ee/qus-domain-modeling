"""Numerical helpers shared by the compartmental models."""

import math

import numpy as np


def steps_per_day(dt):
    """Number of fixed RK4 sub-steps needed so that each step is <= ``dt``."""
    return max(1, int(math.ceil(1.0 / dt - 1e-9)))


def integrate_daily(deriv, y0, dt, days):
    """Integrate ``dy/dt = deriv(y)`` with fixed-step RK4.

    ``dt`` is the maximum step length in days.  The state is sampled once per
    day, so the result has shape ``(days + 1, dim)`` with row 0 equal to
    ``y0``.  Compartment values are kept non-negative; a non-finite state
    raises ValueError.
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
        if not np.all(np.isfinite(y)):
            raise ValueError("numerical integration diverged (non-finite state)")
        out[day] = y
    return out


def peak_summary(values):
    """Return ``(peak_value, peak_index)`` of a 1-D array."""
    values = np.asarray(values, dtype=float)
    index = int(np.argmax(values))
    return float(values[index]), index
