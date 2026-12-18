"""Numerical integration helpers shared by the deterministic epidemic models."""

import math

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for step size ``dt`` (days).

    The step size must satisfy 0 < dt <= 1 day. The effective step is
    1 / round(1 / dt) so that every integer day is hit exactly.
    """
    try:
        dt_value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"incorrect time parameter: dt must be a number, got {dt!r}") from exc
    if not math.isfinite(dt_value) or dt_value <= 0 or dt_value > 1:
        raise ValueError(f"incorrect time parameter: dt must satisfy 0 < dt <= 1 day, got {dt_value}")
    return max(1, int(round(1.0 / dt_value)))


def rk4_integrate(deriv, y0, days, dt=1.0, nonnegative=True):
    """Integrate ``dy/dt = deriv(t, y)`` with classical RK4.

    Parameters
    ----------
    deriv : callable
        Function returning the derivative array for (t, y).
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of whole days to integrate.
    dt : float
        Sub-step size in days (0 < dt <= 1).
    nonnegative : bool
        If True, compartments are clipped at zero after every step.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states) holding the state at each day.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = deriv(t, y)
            k2 = deriv(t + h / 2.0, y + h / 2.0 * k1)
            k3 = deriv(t + h / 2.0, y + h / 2.0 * k2)
            k4 = deriv(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    return out
