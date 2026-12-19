"""Fixed-step fourth-order Runge-Kutta integrator shared by the models.

The integrator advances the state by one day at a time.  Each day is split
into ``round(1 / dt)`` equal sub-steps so that the state is always reported
on integer days.
"""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of RK4 sub-steps used per simulated day.

    Raises
    ------
    ValueError
        If ``dt`` is not in the interval (0, 1].
    """
    if not (0.0 < float(dt) <= 1.0):
        raise ValueError(f"incorrect time parameter: 'dt' must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(deriv: Callable[[np.ndarray], np.ndarray],
                  y0,
                  days: int,
                  dt: float) -> np.ndarray:
    """Integrate an autonomous ODE system from day 0 to day ``days``.

    Parameters
    ----------
    deriv:
        Function mapping a state vector to its time derivative.
    y0:
        Initial state vector.
    days:
        Number of simulated days (positive integer).
    dt:
        Requested step size in days; rounded to ``1 / round(1 / dt)``.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)``; row ``d`` is the state on day ``d``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartments are counts; clip tiny negative round-off values.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
