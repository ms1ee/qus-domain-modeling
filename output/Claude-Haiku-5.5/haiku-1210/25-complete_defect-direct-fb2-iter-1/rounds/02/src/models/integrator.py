"""Explicit integrators shared by the compartmental models."""

import numpy as np

from validation import check_time_params


def _prepare(y0, days, dt):
    """Validate inputs and return (n_days, steps_per_day, initial state)."""
    n_days, steps_per_day = check_time_params(days, dt)
    state = np.asarray(y0, dtype=float).copy()
    if np.any(state < 0):
        raise ValueError("initial state must be non-negative")
    return n_days, steps_per_day, state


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
    n_days, steps_per_day, state = _prepare(y0, days, dt)
    step = 1.0 / steps_per_day
    trajectory = np.empty((n_days + 1, state.size))
    trajectory[0] = state
    for day in range(1, n_days + 1):
        for _ in range(steps_per_day):
            state = state + step * np.asarray(derivative(state), dtype=float)
            # Numerical safeguard: compartments cannot become negative.
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory


def rk4_integrate(derivative, y0, days, dt):
    """Integrate an autonomous ODE system with classical 4th-order Runge-Kutta.

    Same interface and output layout as :func:`euler_integrate`.
    """
    n_days, steps_per_day, state = _prepare(y0, days, dt)
    step = 1.0 / steps_per_day
    trajectory = np.empty((n_days + 1, state.size))
    trajectory[0] = state
    for day in range(1, n_days + 1):
        for _ in range(steps_per_day):
            k1 = np.asarray(derivative(state), dtype=float)
            k2 = np.asarray(derivative(state + 0.5 * step * k1), dtype=float)
            k3 = np.asarray(derivative(state + 0.5 * step * k2), dtype=float)
            k4 = np.asarray(derivative(state + step * k3), dtype=float)
            state = state + (step / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory
