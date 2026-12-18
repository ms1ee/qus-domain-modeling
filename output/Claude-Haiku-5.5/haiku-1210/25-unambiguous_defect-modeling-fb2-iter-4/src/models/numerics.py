"""Shared helpers: parameter checks, configuration merging and a fixed-step RK4 integrator."""

import copy
import math

import numpy as np


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the entries of ``config``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("configuration must be a dictionary")
    merged = copy.deepcopy(defaults)
    merged.update(config)
    return merged


def _to_float(name, value):
    """Convert a parameter to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Validate that a parameter is a finite, non-negative number."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value}")
    return number


def require_positive(name, value):
    """Validate that a parameter is a finite, strictly positive number."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return number


def require_days(days):
    """Validate a simulation length given in whole days (at least 1)."""
    value = _to_float("days", days)
    if value < 1 or not value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(value)


def steps_per_day(dt):
    """Number of integration sub-steps per day for a step size ``dt``."""
    step = require_positive("dt", dt)
    return max(1, int(round(1.0 / step)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with fixed-step RK4 and record daily values.

    Parameters
    ----------
    deriv : callable
        Right-hand side taking a numpy array and returning a numpy array.
    y0 : sequence of float
        Initial state.
    days : int
        Number of days to simulate.
    dt : float
        Integration step size in days (sub-steps per day = round(1/dt)).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states); row k is the state at day k.
    """
    days = require_days(days)
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # compartment counts can never be negative
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical integration produced non-finite values")
    return out
