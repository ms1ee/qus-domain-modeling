"""Numerical helpers shared by the ODE-based compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration steps per simulated day.

    The step size ``dt`` (in days) must be a positive divisor of one day,
    for example 1, 0.5 or 0.1.

    Raises:
        ValueError: if ``dt`` is not a valid step size.
    """
    if not np.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"time step dt must be in (0, 1] days, got {dt}")
    k = int(round(1.0 / dt))
    if k < 1 or abs(1.0 / k - dt) > 1e-9:
        raise ValueError(
            f"time step dt={dt} must divide one day evenly (e.g. 1, 0.5, 0.1)"
        )
    return k


def integrate_rk4(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with classical fourth-order Runge-Kutta.

    Args:
        deriv: callable taking the state vector and returning its derivative.
        y0: initial state vector.
        days: number of simulated days (positive integer).
        dt: integration step in days (divisor of one day).

    Returns:
        numpy array of shape (days + 1, n) holding the state at each day.
    """
    if int(days) != days or days <= 0:
        raise ValueError(f"simulation length must be a positive integer, got {days}")
    k = steps_per_day(dt)
    h = 1.0 / k
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size))
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(k):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical instability: non-finite model values")
    return out
