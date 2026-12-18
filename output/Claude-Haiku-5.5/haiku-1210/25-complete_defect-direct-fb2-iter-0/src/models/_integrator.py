"""Fixed-step fourth-order Runge-Kutta integrator sampled at integer days."""

import math

import numpy as np


def check_time_step(dt):
    """Validate the integration step (in days) and return it as float."""
    try:
        value = float(dt)
    except (TypeError, ValueError):
        raise ValueError(f"dt must be a real number, got {dt!r}") from None
    if not math.isfinite(value) or value <= 0 or value > 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt!r}")
    return value


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day."""
    return max(1, int(round(1.0 / check_time_step(dt))))


def integrate_daily(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(t, y) and return states sampled at each integer day.

    Returns an array of shape (days + 1, n). Negative values produced by the
    numerical scheme are clipped to zero because all compartments are counts.
    Raises ValueError if the solution becomes non-finite.
    """
    days = int(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical instability: non-finite solution encountered")
    return out
