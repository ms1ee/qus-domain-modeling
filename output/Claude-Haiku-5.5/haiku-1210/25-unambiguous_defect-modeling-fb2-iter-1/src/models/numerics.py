"""Shared numerical helpers for the epidemic models.

Provides parameter validation utilities that raise ValueError with a clear
message, and a fixed-step forward Euler integrator that samples the state
once per simulated day.
"""

import math

import numpy as np


def require_positive_finite(name, value):
    """Return ``value`` as float after checking it is a finite number > 0."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float after checking it is a finite number >= 0."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return number


def require_positive_int(name, value):
    """Return ``value`` as int after checking it is a positive integer."""
    number = require_positive_finite(name, value)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def steps_per_day(dt):
    """Return the number of integration sub-steps per simulated day."""
    step = require_positive_finite("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return max(1, int(round(1.0 / step)))


def integrate_euler(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with forward Euler.

    Returns an array of shape (days + 1, n) holding the state at the start
    (day 0) and at the end of each simulated day. Negative values produced by
    the discretisation are clipped to zero because all compartments are counts.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, state.size), dtype=float)
    out[0] = state
    for day in range(1, days + 1):
        for _ in range(n_sub):
            state = np.maximum(state + h * np.asarray(rhs(state), dtype=float), 0.0)
        out[day] = state
    return out
