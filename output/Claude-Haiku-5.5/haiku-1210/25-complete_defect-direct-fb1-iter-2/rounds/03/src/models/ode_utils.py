"""Shared numerical helpers for the compartmental models."""

import numpy as np

from validation import check_positive, check_positive_int


def validate_time_settings(days, dt):
    """Validate the simulation length (days) and time step (days).

    Returns:
        (days, dt) as (int, float).
    """
    days_int = check_positive_int("days", days)
    dt_float = check_positive("dt", dt)
    if dt_float > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    return days_int, dt_float


def steps_per_day(dt):
    """Number of integration sub-steps per day for a time step dt."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with classical RK4, sampling once per day.

    Args:
        rhs: callable returning the derivative array for state y.
        y0: initial state.
        days: number of simulated days.
        dt: integration step in days (sub-steps per day = round(1/dt)).

    Returns:
        Array of shape (days + 1, len(y0)); row k is the state on day k.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((days + 1, y.size))
    traj[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        # Compartment counts cannot be negative; clip numerical undershoot.
        y = np.maximum(y, 0.0)
        traj[day] = y
    if not np.all(np.isfinite(traj)):
        raise FloatingPointError("numerical instability: non-finite states")
    return traj
