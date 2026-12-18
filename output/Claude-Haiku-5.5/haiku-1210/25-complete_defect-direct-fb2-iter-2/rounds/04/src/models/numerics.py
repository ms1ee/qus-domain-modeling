"""Numerical integration utilities shared by the compartmental models."""

from __future__ import annotations

import math
from typing import Callable, Sequence

import numpy as np


def steps_per_day(dt: float) -> int:
    """Number of internal sub-steps per day for a nominal step size ``dt``.

    The effective step is 1/steps_per_day, so output is always one value per day.

    Raises
    ------
    ValueError
        If ``dt`` is not a positive finite number.
    """
    dt = float(dt)
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt!r}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    derivative: Callable[[np.ndarray], np.ndarray],
    initial_state: Sequence[float],
    days: int,
    dt: float = 1.0,
) -> np.ndarray:
    """Integrate an autonomous ODE with classical RK4 on a daily output grid.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states); row k holds the state on day k.
    """
    days = int(days)
    if days < 1:
        raise ValueError("days must be at least 1")
    substeps = steps_per_day(dt)
    h = 1.0 / substeps
    state = np.asarray(initial_state, dtype=float).copy()
    if not np.all(np.isfinite(state)):
        raise ValueError("initial state contains non-finite values")
    trajectory = np.empty((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        trajectory[day] = state
    return trajectory
