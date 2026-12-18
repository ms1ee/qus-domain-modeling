"""Shared explicit fourth-order Runge-Kutta integrator for compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per day for a time step ``dt``.

    The step size actually used is ``1 / steps``, so that sample points fall
    exactly on integer days. ``dt`` must satisfy 0 < dt <= 1.
    """
    dt = float(dt)
    if not np.isfinite(dt) or dt <= 0.0 or dt > 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_daily(derivatives, initial_state, days, dt=1.0, nonnegative=True):
    """Integrate an ODE system and return the state sampled at every integer day.

    Parameters
    ----------
    derivatives : callable
        Function ``f(y) -> dy/dt`` returning a numpy array.
    initial_state : array-like
        Initial values at day 0.
    days : int
        Number of simulated days (the output has ``days + 1`` rows).
    dt : float
        Time step in days, 0 < dt <= 1.
    nonnegative : bool
        If True, compartment values are clamped at zero after every step.

    Returns
    -------
    numpy.ndarray of shape (days + 1, n_states)
    """
    if int(days) < 1:
        raise ValueError(f"days must be >= 1, got {days}")
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.asarray(initial_state, dtype=float).copy()
    if not np.all(np.isfinite(state)) or np.any(state < 0.0):
        raise ValueError("initial state must be finite and non-negative")

    trajectory = np.empty((int(days) + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = derivatives(state)
            k2 = derivatives(state + 0.5 * h * k1)
            k3 = derivatives(state + 0.5 * h * k2)
            k4 = derivatives(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                state = np.maximum(state, 0.0)
        if not np.all(np.isfinite(state)):
            raise RuntimeError("numerical integration diverged; reduce dt")
        trajectory[day] = state
    return trajectory
