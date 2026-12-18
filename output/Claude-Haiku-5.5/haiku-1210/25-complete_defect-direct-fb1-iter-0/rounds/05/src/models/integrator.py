"""Fixed-step Runge-Kutta (RK4) integrator shared by the compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for time step dt (days)."""
    dt = float(dt)
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivative, y0, days, dt=1.0):
    """Integrate dy/dt = derivative(y) for `days` days and record the state every day.

    The effective step is 1/round(1/dt) days so that outputs land exactly on
    whole days. Returns an array of shape (days + 1, len(y0)).
    """
    days = int(days)
    if days < 1:
        raise ValueError("days must be at least 1")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")

    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(derivative(y), dtype=float)
            k2 = np.asarray(derivative(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(derivative(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(derivative(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise RuntimeError("numerical instability detected during integration")
    return out
