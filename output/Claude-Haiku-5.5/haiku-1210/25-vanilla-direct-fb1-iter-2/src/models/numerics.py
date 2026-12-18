"""Shared numerical helpers for the compartmental models."""

import numpy as np


def integrate_rk4(rhs, y0, days, dt=1.0):
    """Integrate ``dy/dt = rhs(y)`` with a fixed-step RK4 scheme.

    The solution is sampled at integer days ``0 .. days``.  Each day is divided
    into ``round(1/dt)`` equal sub-steps (at least one).  Negative values produced by
    numerical error are clipped to zero.

    Returns an array of shape ``(days + 1, len(y0))``.
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
