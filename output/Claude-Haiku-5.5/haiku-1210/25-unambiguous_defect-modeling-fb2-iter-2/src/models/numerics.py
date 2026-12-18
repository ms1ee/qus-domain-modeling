"""Shared numerical helpers: fixed-step RK4 integration and parameter checks.

The compartmental models are ODE systems sampled once per day.
``integrate_daily`` advances the state with classical fourth-order
Runge-Kutta steps of length ``dt`` (sub-divided so that the internal step
divides one day exactly) and returns the state at every integer day.
"""

import math

import numpy as np


def merge_config(defaults, config=None):
    """Return a new dict containing ``defaults`` overridden by ``config``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise TypeError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_number(name, value, minimum=None, strict_min=False):
    """Convert ``value`` to a finite float and check its lower bound.

    Raises:
        ValueError: if the value is not numeric, not finite, or out of range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict_min and number <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {number}")
        if not strict_min and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number}")
    return number


def require_days(days):
    """Validate a positive integer number of simulated days."""
    number = require_number("days", days, 1)
    if number != int(number):
        raise ValueError(f"days must be an integer, got {days!r}")
    return int(number)


def steps_per_day(dt):
    """Number of internal integration steps per simulated day."""
    dt = require_number("dt", dt, 0, strict_min=True)
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) and sample the state once per day.

    Args:
        rhs: Callable returning the derivative as a numpy array.
        y0: Initial state vector.
        days: Number of simulated days.
        dt: Internal time step (days); it is rounded so that steps divide a day.

    Returns:
        numpy.ndarray of shape (days + 1, len(y0)).

    Raises:
        FloatingPointError: if the integration produces non-finite values.
    """
    days = require_days(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative; clip numerical noise.
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out
