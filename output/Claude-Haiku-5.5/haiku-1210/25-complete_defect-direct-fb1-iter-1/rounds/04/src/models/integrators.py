"""Fixed-step explicit Euler integrator for compartment models.

The state is advanced with step ``dt`` (in days) and sampled at every integer
day from day 0 to ``days`` by linear interpolation. For ``dt = 1`` the samples
are exactly the integration steps.
"""

from __future__ import annotations

import math
from typing import Callable

import numpy as np


def integrate_euler(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` with explicit Euler steps of size ``dt``.

    Parameters
    ----------
    rhs : callable
        Function returning the derivative vector for a state vector.
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of simulated days (>= 1).
    dt : float
        Integration step in days (> 0).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states) with the state at each integer day.
    """
    if days < 1:
        raise ValueError("days must be a positive integer")
    if dt <= 0:
        raise ValueError("dt must be positive")
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")

    n_steps = max(1, int(math.ceil(days / dt - 1e-9)))
    times = np.arange(n_steps + 1, dtype=float) * dt
    states = np.empty((n_steps + 1, y.size), dtype=float)
    states[0] = y
    for k in range(n_steps):
        y = y + dt * rhs(y)
        # Compartment counts can never be negative; clip numerical noise.
        y = np.maximum(y, 0.0)
        states[k + 1] = y

    day_grid = np.arange(days + 1, dtype=float)
    out = np.column_stack(
        [np.interp(day_grid, times, states[:, j]) for j in range(y.size)]
    )
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration became unstable; reduce dt")
    return out
