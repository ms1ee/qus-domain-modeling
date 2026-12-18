"""Shared fixed-step classical Runge-Kutta (RK4) integrator for compartment models."""

import numpy as np


def substeps_per_day(dt):
    """Return the number of RK4 sub-steps used per simulated day for step size dt.

    The effective sub-step is 1/round(1/dt), so dt=0.1 gives 10 sub-steps per day.
    """
    if not dt > 0:
        raise ValueError(f"Time step dt must be positive, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) and sample the state at every integer day.

    Args:
        rhs: callable returning the derivative vector for a state vector.
        y0: initial state (sequence of floats).
        days: number of simulated days.
        dt: requested step size in days.

    Returns:
        numpy array of shape (days + 1, n_states); row k is the state on day k.
    """
    n_sub = substeps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Counts cannot be negative; clamp tiny numerical undershoots.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
