"""Shared fixed-step fourth-order Runge-Kutta integrator for ODE models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day_from_dt(dt: float) -> int:
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    return max(1, int(round(1.0 / float(dt))))


def integrate_rk4(derivatives: Callable[[np.ndarray], np.ndarray], y0,
                  days: int, dt: float, nonnegative: bool = True) -> np.ndarray:
    """Integrate dy/dt = f(y) and sample the state once per day.

    Returns an array of shape (days + 1, len(y0)); row ``k`` is the state at day k.
    The effective step is 1 / round(1/dt) days.
    """
    days = int(days)
    if days < 0:
        raise ValueError("days must be non-negative")
    steps = steps_per_day_from_dt(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = derivatives(y)
            k2 = derivatives(y + 0.5 * h * k1)
            k3 = derivatives(y + 0.5 * h * k2)
            k4 = derivatives(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    return out
