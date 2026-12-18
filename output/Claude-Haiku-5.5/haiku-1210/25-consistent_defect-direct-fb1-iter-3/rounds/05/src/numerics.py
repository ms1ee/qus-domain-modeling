"""Numerical integration utilities shared by the compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per day for the time step dt."""
    if not np.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 (got {dt})")
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(derivative, y0, days, dt=1.0):
    """Integrate dy/dt = derivative(y) with the classical Runge-Kutta method.

    Returns an array of shape (days + 1, len(y0)) sampled at integer days
    0..days. Values are clipped at zero after each step to keep compartments
    non-negative.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    n_days = int(days)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        out[day] = y
    return out
