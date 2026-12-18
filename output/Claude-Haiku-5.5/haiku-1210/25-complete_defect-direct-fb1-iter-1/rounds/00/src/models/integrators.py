"""Fixed-step fourth-order Runge-Kutta integrator for compartment models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def integrate_rk4(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    steps_per_day: int,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` and sample the state once per day.

    Parameters
    ----------
    rhs : callable
        Function returning the derivative vector for a state vector.
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of simulated days.
    steps_per_day : int
        Number of integration steps per day; the step size is 1/steps_per_day.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states) with the state at each integer day.
    """
    if days < 1 or steps_per_day < 1:
        raise ValueError("days and steps_per_day must be positive")
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative; clip numerical noise.
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration became unstable; reduce dt")
    return out
