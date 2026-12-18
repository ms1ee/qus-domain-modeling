"""Shared numerical integration utilities for the compartmental models."""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from validation import require_positive, require_positive_int


def steps_per_day(dt: Any) -> int:
    """Return the number of integration sub-steps per day for a requested step dt.

    The effective step is 1 / steps_per_day, i.e. dt is rounded so that an
    integer number of steps fits into one day. Steps larger than one day are
    clipped to one day so that daily output is always produced.
    """
    value = require_positive("dt", dt)
    return max(1, int(round(1.0 / value)))


def rk4_integrate(
    deriv: Callable[[float, np.ndarray], np.ndarray],
    y0: Any,
    days: Any,
    dt: Any = 1.0,
) -> np.ndarray:
    """Integrate dy/dt = deriv(t, y) with classical RK4 and sample once per day.

    Returns an array of shape (days + 1, n_states). Negative values produced by
    numerical error are clipped to zero. A non-finite state raises ValueError.
    """
    n_days = require_positive_int("days", days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((n_days + 1, y.size), dtype=float)
    trajectory[0] = y
    t = 0.0
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = deriv(t, y)
            k2 = deriv(t + 0.5 * h, y + 0.5 * h * k1)
            k3 = deriv(t + 0.5 * h, y + 0.5 * h * k2)
            k4 = deriv(t + h, y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        if not np.all(np.isfinite(y)):
            raise ValueError("numerical integration diverged; check the parameter values")
        trajectory[day] = y
    return trajectory
