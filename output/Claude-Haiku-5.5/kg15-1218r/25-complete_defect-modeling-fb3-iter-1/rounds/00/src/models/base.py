"""Shared numerical helpers for the compartmental models."""

import numpy as np


def merge_config(defaults, config):
    """Return a new dictionary with ``config`` values overriding ``defaults``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("configuration must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def steps_per_day(dt):
    """Number of fixed RK4 sub-steps per day for a step ``dt`` (fraction of a day)."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with the classical fourth-order Runge-Kutta scheme.

    Parameters
    ----------
    deriv : callable
        Function mapping a state vector to its time derivative.
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of simulated days.
    dt : float
        Step length as a fraction of a day (0 < dt <= 1). The step is rounded
        so that an integer number of sub-steps fits in one day.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)) sampled at integer days.
    """
    days = int(days)
    sub_steps = steps_per_day(dt)
    h = 1.0 / sub_steps
    y = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")

    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(sub_steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical instability: simulation produced non-finite values")
    return out
