"""Numerical integration helpers shared by the compartmental models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of Runge-Kutta sub-steps used for each simulated day."""
    if not np.isfinite(dt) or dt <= 0.0:
        raise ValueError(f"dt must be a positive number, got {dt}")
    if dt > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(derivatives: Callable[[float, np.ndarray], np.ndarray],
                  y0, days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and sample it once per day.

    The effective sub-step is ``1 / round(1 / dt)`` days, which keeps the output
    grid aligned with integer days. Negative compartment values produced by
    numerical error are clipped to zero.

    Returns an array of shape ``(days + 1, n_states)``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")
    days = int(days)
    if days < 0:
        raise ValueError("days must be non-negative")
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = derivatives(t, y)
            k2 = derivatives(t + h / 2.0, y + h / 2.0 * k1)
            k3 = derivatives(t + h / 2.0, y + h / 2.0 * k2)
            k4 = derivatives(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        trajectory[day] = y
    return trajectory
