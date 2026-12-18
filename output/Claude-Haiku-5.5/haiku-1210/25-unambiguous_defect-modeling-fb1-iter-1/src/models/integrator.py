"""Fixed-step fourth-order Runge-Kutta integrator for compartmental ODE systems."""

import numpy as np


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day for a step size dt in (0, 1]."""
    return max(1, int(round(1.0 / dt)))


def integrate(rhs, y0, days, dt, clip_negative=True):
    """Integrate dy/dt = rhs(t, y) and sample the state at integer days.

    Args:
        rhs: callable (t, y) -> dy/dt as a numpy array.
        y0: initial state vector.
        days: number of simulated days.
        dt: requested step size in days; the effective step is 1 / round(1 / dt).
        clip_negative: clip compartment values at zero after each step.

    Returns:
        numpy array of shape (days + 1, len(y0)); row k is the state on day k.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if clip_negative:
                y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    return out
