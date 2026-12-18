"""Fixed-step RK4 integrator shared by the deterministic compartment models.

The time step ``dt`` is expressed in days. Each day is subdivided into
``round(1/dt)`` equal RK4 sub-steps (at least one). Results are sampled once
per day, so the returned array has ``days + 1`` rows (day 0 to day ``days``).
"""

from __future__ import annotations

from typing import Callable, Sequence

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps used per simulated day."""
    dt_value = float(dt)
    if not np.isfinite(dt_value) or dt_value <= 0:
        raise ValueError(f"time step dt must be positive, got {dt}")
    return max(1, int(round(1.0 / dt_value)))


def rk4_integrate(
    rhs: Callable[[float, np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(t, y)`` and sample the state once per day.

    Parameters
    ----------
    rhs : callable
        Right-hand side returning the derivative vector.
    y0 : sequence of float
        Initial state at day 0.
    days : int
        Number of simulated days.
    dt : float
        Requested time step in days.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states).
    """
    n_days = int(days)
    if n_days < 1:
        raise ValueError(f"simulation days must be >= 1, got {days}")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub

    state = np.asarray(y0, dtype=float).copy()
    out = np.zeros((n_days + 1, state.size), dtype=float)
    out[0] = state
    t = 0.0
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(rhs(t, state), dtype=float)
            k2 = np.asarray(rhs(t + h / 2.0, state + h / 2.0 * k1), dtype=float)
            k3 = np.asarray(rhs(t + h / 2.0, state + h / 2.0 * k2), dtype=float)
            k4 = np.asarray(rhs(t + h, state + h * k3), dtype=float)
            state = state + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative; clip round-off errors.
            state = np.maximum(state, 0.0)
            t += h
        out[day] = state
    return out
