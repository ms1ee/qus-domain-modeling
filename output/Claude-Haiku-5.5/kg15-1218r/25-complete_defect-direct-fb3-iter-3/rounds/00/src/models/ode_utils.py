"""Fixed-step Runge-Kutta integrator shared by the compartmental models."""

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps needed for one day of length ``dt``."""
    if dt <= 0:
        raise ValueError("dt must be positive")
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) with classical RK4.

    Returns an array of shape (days + 1, n_states) sampled at integer days,
    starting with the initial state at day 0. Compartments are clipped at
    zero after each step to avoid small negative numerical artefacts.
    """
    if days < 1:
        raise ValueError("days must be at least 1")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((int(days) + 1, y.size))
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        out[day] = y
    return out
