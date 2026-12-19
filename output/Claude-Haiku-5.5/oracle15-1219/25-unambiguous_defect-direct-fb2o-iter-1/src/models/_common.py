"""Shared numerical helpers used by the compartmental models."""

import numpy as np

from validation import check_positive


def steps_per_day(dt):
    """Return the number of Runge-Kutta sub-steps used per simulated day."""
    step = check_positive("dt", dt)
    return max(1, int(round(1.0 / step)))


def time_axis(days):
    """Return the day indices 0..days as a float array."""
    return np.arange(days + 1, dtype=float)


def integrate_rk4(derivative, initial_state, days, dt):
    """Integrate an ODE system with classical 4th-order Runge-Kutta.

    Args:
        derivative: callable mapping a state array to its time derivative.
        initial_state: sequence with the initial compartment values at day 0.
        days: number of simulated days.
        dt: time step in days (rounded to 1/k of a day).

    Returns:
        numpy array of shape (days + 1, n_compartments) sampled once per day.
        Values are clipped at zero to keep compartments non-negative.
    """
    n_steps = steps_per_day(dt)
    h = 1.0 / n_steps
    state = np.asarray(initial_state, dtype=float).copy()
    trajectory = np.zeros((days + 1, state.size))
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(n_steps):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(np.nan_to_num(state, nan=0.0), 0.0)
        trajectory[day] = state
    return trajectory
