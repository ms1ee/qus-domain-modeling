"""Numerical integration utilities shared by the compartmental models."""

import math

import numpy as np


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per day so that the step is <= dt.

    Raises ValueError for non-numeric, non-positive or out-of-range ``dt``.
    """
    if isinstance(dt, bool) or not isinstance(dt, (int, float, np.integer, np.floating)):
        raise ValueError(f"Time step 'dt' must be a number, got {dt!r}")
    dt = float(dt)
    if not math.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"Time step 'dt'={dt} is out of range (0, 1] days")
    return int(math.ceil(1.0 / dt - 1e-9))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(y)`` with classical RK4.

    Returns an array of shape ``(days + 1, len(y0))`` containing the state at
    the start (day 0) and at the end of every day. Negative values produced by
    the discretisation are clipped to zero because the compartments are counts.
    """
    spd = steps_per_day(dt)
    h = 1.0 / spd
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(spd):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
