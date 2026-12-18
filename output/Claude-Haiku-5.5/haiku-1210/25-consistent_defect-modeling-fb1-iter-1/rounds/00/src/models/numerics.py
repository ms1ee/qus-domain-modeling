"""Numerical integration helpers shared by the compartment models.

All rates are expressed per day. The integrator advances the state with
classical fourth-order Runge-Kutta sub-steps of size ``1 / steps_per_day`` and
returns the state once per day, so every output array has ``days + 1`` values
(day 0 up to day ``days``).
"""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps used per simulated day.

    Args:
        dt: Requested time step in days (expected 0 < dt <= 1).

    Returns:
        ``round(1 / dt)``, at least 1.

    Raises:
        ValueError: If ``dt`` is not strictly positive.
    """
    if not dt > 0:
        raise ValueError(f"time step dt must be positive, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_step(rhs: Callable[[np.ndarray], np.ndarray],
             y: np.ndarray, h: float) -> np.ndarray:
    """Advance the state ``y`` by one classical RK4 step of size ``h``."""
    k1 = rhs(y)
    k2 = rhs(y + 0.5 * h * k1)
    k3 = rhs(y + 0.5 * h * k2)
    k4 = rhs(y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def integrate_daily(rhs: Callable[[np.ndarray], np.ndarray],
                    y0,
                    days: int,
                    dt: float = 1.0,
                    clip: bool = True) -> np.ndarray:
    """Integrate an ODE system and sample the state once per day.

    Args:
        rhs: Function returning the time derivative (per day) of the state.
        y0: Initial state vector.
        days: Number of simulated days (>= 1).
        dt: Time step in days; determines sub-steps per day.
        clip: If True, negative compartment values are set to zero after
            each step (compartments represent counts).

    Returns:
        Array of shape ``(days + 1, len(y0))``.

    Raises:
        ValueError: If ``days`` < 1 or ``dt`` is not positive.
    """
    if int(days) < 1:
        raise ValueError(f"days must be at least 1, got {days}")
    n_steps = steps_per_day(dt)
    h = 1.0 / n_steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_steps):
            y = rk4_step(rhs, y, h)
            if clip:
                np.maximum(y, 0.0, out=y)
        out[day] = y
    return out
