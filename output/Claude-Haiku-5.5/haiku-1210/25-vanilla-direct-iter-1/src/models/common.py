"""Shared helpers: fixed-step RK4 integration and parameter validation."""

import math

import numpy as np


def is_number(value):
    """Return True if ``value`` is a finite real number (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def require_number(name, value):
    """Return ``value`` as float or raise ValueError if it is not a finite number."""
    if not is_number(value):
        raise ValueError(f"parameter '{name}' must be a finite number, got {value!r}")
    return float(value)


def require_non_negative(name, value):
    """Raise ValueError for negative parameter values."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"negative value detected: parameter '{name}'={number} must not be negative")
    return number


def require_positive(name, value):
    """Raise ValueError for zero or negative parameter values."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"parameter '{name}' must be positive, got {number}")
    return number


def require_in_range(name, value, low, high):
    """Raise ValueError if the parameter lies outside [low, high]."""
    number = require_number(name, value)
    if not low <= number <= high:
        raise ValueError(f"out-of-range parameter '{name}'={number}, expected within [{low}, {high}]")
    return number


def validate_population(total):
    """Check that the total population is a positive number."""
    number = require_number("N", total)
    if number <= 0:
        raise ValueError(f"abnormal population value N={number}: total population must be positive")
    return number


def validate_time(days, dt):
    """Check the time parameters and return ``(int(days), float(dt))``."""
    if not is_number(days) or float(days) != int(float(days)) or float(days) <= 0:
        raise ValueError(f"incorrect time parameter days={days!r}: must be a positive integer")
    if not is_number(dt) or not 0 < float(dt) <= 1:
        raise ValueError(f"incorrect time parameter dt={dt!r}: time step must satisfy 0 < dt <= 1 day")
    inverse = 1.0 / float(dt)
    if abs(inverse - round(inverse)) > 1e-9:
        raise ValueError(f"incorrect time parameter dt={dt!r}: 1/dt must be an integer")
    return int(days), float(dt)


def validate_initial_conditions(total, initial):
    """Check non-negativity and that the initial compartments sum to ``total``.

    ``initial`` maps compartment names to values.
    """
    values = {}
    for name, value in initial.items():
        number = require_number(name, value)
        if number < 0:
            raise ValueError(f"negative initial condition {name}={number} is not allowed")
        values[name] = number
    summed = sum(values.values())
    if abs(summed - total) > 1e-6 * max(1.0, total):
        names = " + ".join(values.keys())
        raise ValueError(
            f"abnormal initial conditions: {names} = {summed:g}, but they must sum to N={total:g}"
        )
    return values


def integrate_rk4(deriv, y0, days, dt):
    """Integrate an autonomous ODE system with fixed-step RK4.

    Parameters
    ----------
    deriv : callable
        ``deriv(y) -> ndarray`` returning dy/dt.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Step length in days; ``1/dt`` must be an integer.

    Returns
    -------
    ndarray of shape (days + 1, len(y0)); row k is the state at day k.
    """
    n_sub = int(round(1.0 / dt))
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip tiny numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
