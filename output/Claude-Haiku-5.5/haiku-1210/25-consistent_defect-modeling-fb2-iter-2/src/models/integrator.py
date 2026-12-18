"""Shared numerical helpers for the compartmental models.

Models are integrated with a fixed-step fourth-order Runge-Kutta scheme.
Outputs are sampled once per day; ``dt`` is the internal step size and is
rounded to the nearest 1/k of a day.
"""
from __future__ import annotations

import math

import numpy as np


def steps_per_day(dt) -> int:
    """Return the number of internal integration steps per simulated day."""
    try:
        value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"time step 'dt' must be numeric, got {dt!r}") from exc
    if not math.isfinite(value) or not 0 < value <= 1:
        raise ValueError(f"time step 'dt' must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / value)))


def integrate_daily(rhs, y0, days: int, dt, nonnegative: bool = True) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` and return states sampled at days 0..days.

    Returns an array of shape (days + 1, len(y0)).
    """
    substeps = steps_per_day(dt)
    h = 1.0 / substeps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = np.asarray(rhs(y), dtype=float)
            k2 = np.asarray(rhs(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(rhs(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(rhs(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        trajectory[day] = y
    return trajectory


def safe_ratio(numerator: float, denominator: float) -> float:
    """Compute numerator / denominator without raising ZeroDivisionError.

    A zero denominator yields +inf when the numerator is positive (for
    example R0 = beta/gamma with gamma = 0) and 0.0 otherwise.
    """
    if denominator == 0:
        return math.inf if numerator > 0 else 0.0
    return numerator / denominator
