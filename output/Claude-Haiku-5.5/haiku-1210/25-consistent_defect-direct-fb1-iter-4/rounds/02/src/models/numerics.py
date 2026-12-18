"""Numerical integration helpers shared by the deterministic models."""

import math

import numpy as np


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per simulated day for step size ``dt``.

    The effective step is ``1 / steps_per_day``, i.e. ``dt`` rounded so that an
    integer number of steps fits into one day.
    """
    if not math.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(
            f"Incorrect time parameter: dt must satisfy 0 < dt <= 1 day, got {dt}."
        )
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` from day 0 to ``days`` with classical RK4.

    The state is recorded once per simulated day.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, len(y0))``.
    """
    n_sub = steps_per_day(float(dt))
    h = 1.0 / n_sub
    days = int(days)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day + 1] = y
    return out
