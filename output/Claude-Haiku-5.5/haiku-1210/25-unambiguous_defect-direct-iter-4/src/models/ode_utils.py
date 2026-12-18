"""Shared fixed-step Runge-Kutta (RK4) integrator for the compartmental models."""

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    if dt is None or not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) from day 0 to ``days``.

    The state is recorded at every integer day. Values are clipped at zero
    so that population counts remain non-negative.

    Returns an array of shape (days + 1, len(y0)).
    """
    n_days = int(round(days))
    if n_days < 1:
        raise ValueError(f"days must be at least 1, got {days}")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((n_days + 1, y.size))
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out
