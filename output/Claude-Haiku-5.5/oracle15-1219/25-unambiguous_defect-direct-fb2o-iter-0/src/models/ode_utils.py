"""Shared numerical integration and parameter validation helpers."""

import math

import numpy as np


def require_finite(name, value):
    """Return ``value`` as a float after checking that it is a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float, rejecting negative numbers."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, rejecting zero and negative numbers."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_days(days):
    """Return the number of simulated days as a positive integer."""
    number = require_finite("days", days)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def require_dt(dt):
    """Return the time step in days; it must be positive and at most one day."""
    number = require_positive("dt", dt)
    if number > 1:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return number


def merge_config(defaults, config=None):
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is not None and not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    if config:
        merged.update(config)
    return merged


def check_population(total_population, compartments):
    """Check non-negative initial compartments that must sum to the population."""
    for name, value in compartments.items():
        require_non_negative(name, value)
    total = float(sum(compartments.values()))
    if abs(total - total_population) > 1e-6 * max(1.0, total_population):
        raise ValueError(
            f"initial compartments sum to {total:g}, which must equal N={total_population:g}"
        )


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with classical RK4, sampled once per day.

    Parameters
    ----------
    deriv : callable
        Right-hand side returning a numpy array of the same size as ``y``.
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of simulated days.
    dt : float
        Requested step in days; rounded so that it divides one day evenly.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state at day k.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
