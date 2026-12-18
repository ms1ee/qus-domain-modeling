"""Numerical integration utilities shared by the compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per simulated day for step ``dt``."""
    try:
        step = float(dt)
    except (TypeError, ValueError):
        raise ValueError(f"time step dt must be numeric, got {dt!r}") from None
    if not np.isfinite(step) or step <= 0:
        raise ValueError(f"time step dt must be a positive finite number, got {dt!r}")
    return max(1, int(round(1.0 / step)))


def rk4_integrate(deriv, y0, days, dt=0.1):
    """Integrate dy/dt = deriv(y) with classical RK4, sampled once per day.

    Parameters
    ----------
    deriv : callable
        Function returning the derivative array for a state array.
    y0 : array-like
        Initial state.
    days : int
        Number of simulated days (positive integer).
    dt : float
        Integration step in days; it is rounded to 1/k for an integer k
        sub-steps per day.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_compartments); row d is the state on day d.
    """
    try:
        n_days = int(days)
    except (TypeError, ValueError):
        raise ValueError(f"days must be a positive integer, got {days!r}") from None
    if n_days != days or n_days < 1:
        raise ValueError(f"days must be a positive integer, got {days!r}")

    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(state)):
        raise ValueError("initial state contains non-finite values")

    out = np.empty((n_days + 1, state.size), dtype=float)
    out[0] = state
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = deriv(state)
            k2 = deriv(state + 0.5 * h * k1)
            k3 = deriv(state + 0.5 * h * k2)
            k4 = deriv(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative; guard against
            # round-off produced by large rates.
            state = np.maximum(state, 0.0)
        out[day] = state
    return out
