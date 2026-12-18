"""Explicit Euler integrator shared by the compartmental models."""

import numpy as np

from validation import check_time_params


def euler_integrate(derivative, y0, days, dt):
    """Integrate an autonomous ODE system with the explicit Euler method.

    Args:
        derivative: Callable mapping a state vector to its time derivative.
        y0: Initial state vector (non-negative).
        days: Number of days to simulate.
        dt: Step length in days (must divide one day).

    Returns:
        numpy.ndarray: Array of shape (days + 1, n_states); row k is the
        state at the end of day k.
    """
    n_days, steps_per_day = check_time_params(days, dt)
    step = 1.0 / steps_per_day
    state = np.asarray(y0, dtype=float).copy()
    if np.any(state < 0):
        raise ValueError("initial state must be non-negative")
    trajectory = np.empty((n_days + 1, state.size))
    trajectory[0] = state
    for day in range(1, n_days + 1):
        for _ in range(steps_per_day):
            state = state + step * np.asarray(derivative(state), dtype=float)
            # Numerical safeguard: compartments cannot become negative.
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory
