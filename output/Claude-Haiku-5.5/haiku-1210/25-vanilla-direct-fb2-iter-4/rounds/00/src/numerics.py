"""Numerical integration helpers shared by the compartmental models."""

import numpy as np


def rk4_integrate(rhs, y0, dt, steps):
    """Integrate dy/dt = rhs(y) with the classical fourth-order Runge-Kutta scheme.

    Returns an array of shape (steps + 1, len(y0)) including the initial state.
    """
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((steps + 1, y.size))
    traj[0] = y
    for k in range(steps):
        k1 = rhs(y)
        k2 = rhs(y + 0.5 * dt * k1)
        k3 = rhs(y + 0.5 * dt * k2)
        k4 = rhs(y + dt * k3)
        y = y + (dt / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        traj[k + 1] = y
    return traj


def simulate_daily(rhs, y0, days, dt):
    """Integrate with step ``dt`` and sample the state at each whole day 0..days.

    Returns an array of shape (days + 1, len(y0)).
    """
    days = int(days)
    steps = int(round(days / dt))
    traj = rk4_integrate(rhs, y0, dt, steps)
    idx = np.rint(np.arange(days + 1) / dt).astype(int)
    idx = np.clip(idx, 0, steps)
    return traj[idx]
