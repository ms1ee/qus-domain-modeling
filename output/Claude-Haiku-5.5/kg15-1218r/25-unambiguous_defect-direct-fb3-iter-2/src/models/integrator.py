"""Fixed-step fourth-order Runge-Kutta integrator shared by the compartment models.

The time unit is one day. ``dt`` (in days) is the requested step; the integrator uses
``round(1/dt)`` sub-steps per day so that results are sampled exactly once per day.
"""

from typing import Callable

import numpy as np

from validation import check_days, check_time_step


def steps_per_day(dt) -> int:
    """Number of integration sub-steps per day for a requested step ``dt``."""
    dt = check_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    deriv: Callable[[np.ndarray], np.ndarray],
    y0,
    days,
    dt,
    clip_min: float = 0.0,
) -> np.ndarray:
    """Integrate ``dy/dt = deriv(y)`` from day 0 to day ``days``.

    Returns an array of shape (days + 1, len(y0)) holding the state at every whole day.
    Values are clipped to ``clip_min`` to keep compartment counts non-negative.
    """
    days = check_days(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if clip_min is not None:
                y = np.maximum(y, clip_min)
        out[day] = y
    return out
