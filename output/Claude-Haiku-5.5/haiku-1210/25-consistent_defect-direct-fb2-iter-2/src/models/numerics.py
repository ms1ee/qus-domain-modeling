"""Shared numerical helpers: time-grid validation and fixed-step RK4 integration."""

import numpy as np


def validate_time_grid(days, dt):
    """Raise ValueError if the simulation length or step size is invalid."""
    if isinstance(days, bool) or not isinstance(days, (int, np.integer)):
        raise ValueError(f"Incorrect time parameter: days must be an integer, got {days!r}")
    if days <= 0:
        raise ValueError(f"Incorrect time parameter: days must be positive, got {days}")
    if not isinstance(dt, (int, float, np.integer, np.floating)) or not np.isfinite(dt):
        raise ValueError(f"Incorrect time parameter: dt must be a finite number, got {dt!r}")
    if not (0 < dt <= 1):
        raise ValueError(f"Incorrect time parameter: dt must satisfy 0 < dt <= 1, got {dt}")


def integrate(rhs, y0, days, dt):
    """
    Integrate dy/dt = rhs(y) with classical RK4.

    The day grid is 0..days. Each day is split into round(1/dt) equal sub-steps,
    so the state is recorded exactly once per day.

    Returns an array of shape (days + 1, len(y0)).
    """
    n_sub = max(1, int(round(1.0 / dt)))
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)  # compartments cannot become negative
        out[day] = y
    return out
