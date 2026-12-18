"""Numerical helpers shared by the deterministic models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps per simulated day.

    Raises ValueError if dt is not in the interval (0, 1].
    """
    if isinstance(dt, bool) or not isinstance(dt, (int, float, np.integer, np.floating)):
        raise ValueError(f"dt must be a number, got {dt!r}")
    if not (0 < dt <= 1):
        raise ValueError(f"dt must lie in (0, 1], got {dt}")
    return max(1, int(round(1.0 / dt)))


def euler_daily(deriv: Callable[[np.ndarray], np.ndarray], y0, days: int, dt: float = 1.0) -> np.ndarray:
    """Integrate dy/dt = deriv(y) with explicit Euler and sample once per day.

    Returns an array of shape (days + 1, len(y0)); row d holds the state on day d.
    Compartment values are clipped at zero to avoid small negative numbers caused
    by discretisation.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            y = y + h * np.asarray(deriv(y), dtype=float)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
