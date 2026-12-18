"""Shared numerical helpers for the epidemic models."""

from __future__ import annotations

import math
from typing import Callable

import numpy as np

#: Upper bound for per-day rates; larger values are reported as out of range.
MAX_DAILY_RATE = 100.0


def is_number(value) -> bool:
    """Return True for real numeric scalars; booleans are not accepted."""
    if isinstance(value, (bool, np.bool_)):
        return False
    return isinstance(value, (int, float, np.integer, np.floating))


def substeps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for time step ``dt``.

    The effective step is ``1 / substeps_per_day(dt)`` days, so ``dt = 1``
    gives one step per day and ``dt = 0.1`` gives ten steps per day.
    Raises ValueError unless ``dt`` is a finite number with 0 < dt <= 1 day
    (never divides by zero).
    """
    if not is_number(dt) or not math.isfinite(float(dt)):
        raise ValueError(f"time step dt must be a finite number, got {dt!r}")
    if not (0.0 < float(dt) <= 1.0):
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {dt!r}")
    return max(1, int(round(1.0 / float(dt))))


def integrate_rk4(
    deriv: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate ``dy/dt = deriv(y)`` with classical RK4 and return daily samples.

    Returns an array of shape ``(days + 1, len(y0))``; row ``k`` is the state
    on day ``k``. ``days`` must be a non-negative integer (0 returns only the
    initial state). Negative values produced by round-off are clipped to zero.
    """
    if not is_number(days) or not math.isfinite(float(days)) or float(days) < 0 \
            or not float(days).is_integer():
        raise ValueError(f"days must be a non-negative integer, got {days!r}")
    y = np.asarray(y0, dtype=float).copy()
    n_sub = substeps_per_day(dt)
    h = 1.0 / n_sub
    n_days = int(days)
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
