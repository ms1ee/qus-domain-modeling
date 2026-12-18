"""Numerical integration helpers shared by the compartmental models."""
from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of RK4 sub-steps per day for step size ``dt`` (days).

    The step is shortened so that an integer number of sub-steps fills one day.
    """
    if not 0 < dt <= 1:
        raise ValueError(f"time step dt must be in (0, 1] day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_daily(
    rhs: Callable[[float, np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and record once per day.

    Args:
        rhs: Function ``rhs(t, y)`` returning ``dy/dt`` as an array.
        y0: Initial state vector.
        days: Number of days to simulate.
        dt: Sub-step size in days (in (0, 1]).

    Returns:
        Array of shape ``(days + 1, len(y0))`` with states at day 0..days.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for k in range(n_sub):
            t = day + k * h
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        # Compartment counts can never be negative; clip numerical undershoot.
        y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
