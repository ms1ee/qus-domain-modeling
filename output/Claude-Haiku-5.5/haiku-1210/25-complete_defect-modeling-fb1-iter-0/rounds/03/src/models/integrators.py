"""Fixed-step Runge-Kutta integration sampled on a daily grid."""

from __future__ import annotations

from typing import Callable, Sequence

import numpy as np

from .base import require_time_step


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for a step size dt."""
    dt = require_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def rk4_daily(
    deriv: Callable[[float, np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
    nonnegative: bool = True,
) -> np.ndarray:
    """Integrate dy/dt = deriv(t, y) with classical RK4.

    Returns an array of shape (days + 1, n) containing the state at day 0..days.
    The effective step is 1 / round(1/dt) days so that each day is hit exactly.
    """
    if days < 1:
        raise ValueError("days must be >= 1")
    spd = steps_per_day(dt)
    h = 1.0 / spd
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(spd):
            k1 = deriv(t, y)
            k2 = deriv(t + h / 2.0, y + h / 2.0 * k1)
            k3 = deriv(t + h / 2.0, y + h / 2.0 * k2)
            k4 = deriv(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out
