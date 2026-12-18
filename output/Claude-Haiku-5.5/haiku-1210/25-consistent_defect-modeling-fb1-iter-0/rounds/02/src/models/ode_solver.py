"""Fixed-step fourth-order Runge-Kutta integrator returning one sample per day."""
from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps per day for the time step dt."""
    if not np.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs: Callable[[float, np.ndarray], np.ndarray], y0, days: int,
                    dt: float = 0.1, nonnegative: bool = True) -> np.ndarray:
    """Integrate dy/dt = rhs(t, y) from day 0 to day `days`.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    """
    if int(days) != days or days <= 0:
        raise ValueError(f"days must be a positive integer, got {days}")
    days = int(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out
