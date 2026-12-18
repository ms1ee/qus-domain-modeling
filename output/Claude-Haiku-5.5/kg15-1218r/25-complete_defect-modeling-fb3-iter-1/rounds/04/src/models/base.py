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


def day_step_sizes(dt):
    """Return the list of step lengths that together cover exactly one day.

    Full steps of length ``dt`` are used, followed by a shorter final step if
    ``1 / dt`` is not an integer, so that every integer day is hit exactly.
    """
    if not 0.0 < dt <= 1.0:
        raise ValueError("dt must satisfy 0 < dt <= 1")
    full = int(np.floor(1.0 / dt + 1e-9))
    steps = [dt] * full
    remainder = 1.0 - full * dt
    if remainder > 1e-9:
        steps.append(remainder)
    return steps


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
        Step length as a fraction of a day (0 < dt <= 1). The state is sampled
        exactly at each integer day.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)) sampled at integer days.
    """
    days = int(days)
    if days < 0:
        raise ValueError("days must be non-negative")
    steps = day_step_sizes(dt)
    y = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")

    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for h in steps:
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day + 1] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical instability: simulation produced non-finite values")
    return out
