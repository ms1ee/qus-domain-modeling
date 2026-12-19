"""Shared numerical helpers: parameter checks, time settings and an RK4 integrator."""

import math

import numpy as np


def check_number(name, value, minimum=None, strict=False):
    """Return ``value`` as a float after checking that it is finite and not below ``minimum``.

    Raises ValueError with a descriptive message when the check fails.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and number <= minimum:
            raise ValueError(f"{name} must be > {minimum}, got {number}")
        if not strict and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number}")
    return number


def check_int(name, value, minimum=1):
    """Return ``value`` as an int after checking it is an integer not below ``minimum``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    number = check_number(name, value, minimum=minimum)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def check_time_settings(days, dt):
    """Validate the simulation length (whole days >= 1) and the time step (> 0)."""
    days = check_int("days", days, minimum=1)
    dt = check_number("dt", dt, minimum=0, strict=True)
    return days, dt


def steps_per_day(dt):
    """Number of integration sub-steps in one day for a time step ``dt`` (in days)."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt, nonnegative=True):
    """Integrate an ODE system with the classical fourth-order Runge-Kutta method.

    Args:
        deriv: callable ``deriv(y) -> ndarray`` returning dy/dt.
        y0: initial state vector.
        days: number of days to integrate.
        dt: time step in days (sub-steps per day are derived from it).
        nonnegative: clip state variables at zero after each step.

    Returns:
        ndarray of shape (days + 1, n_states); row k is the state at day k.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    return out
