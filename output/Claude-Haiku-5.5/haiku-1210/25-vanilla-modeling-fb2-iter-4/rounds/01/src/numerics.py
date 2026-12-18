"""Numerical helpers shared by the epidemic models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps used per simulated day.

    dt is the time step in days and must lie in (0, 1].
    """
    try:
        value = float(dt)
    except (TypeError, ValueError):
        raise ValueError(f"dt must be a number in (0, 1], got {dt!r}")
    if not 0.0 < value <= 1.0:
        raise ValueError(f"dt must lie in (0, 1], got {dt}")
    return max(1, int(round(1.0 / value)))


def integrate_daily(rhs, y0, days, dt=1.0, nonnegative=True):
    """Integrate an ODE system with classical RK4 and return one row per day.

    Parameters
    ----------
    rhs : callable(y) -> ndarray
        Right-hand side of the system.
    y0 : sequence of float
        Initial state at day 0.
    days : int
        Number of simulated days.
    dt : float
        Time step in days (sub-steps of 1/round(1/dt) days are used).
    nonnegative : bool
        Clip compartments at zero after every step (numerical safeguard).

    Returns
    -------
    ndarray of shape (days + 1, n_states)
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    days = int(days)
    if days < 1:
        raise ValueError(f"days must be a positive integer, got {days}")
    y = np.array(y0, dtype=float)
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                np.maximum(y, 0.0, out=y)
        out[day] = y
    return out
