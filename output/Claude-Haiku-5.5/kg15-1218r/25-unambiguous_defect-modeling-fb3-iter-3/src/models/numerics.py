"""Shared numerical integration and parameter validation utilities."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return a new dict with ``defaults`` overridden by ``config``.

    Raises ValueError when ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, dict):
        raise ValueError(
            f"configuration must be a dict, got {type(config).__name__}")
    merged.update(config)
    return merged


def require_finite(name, value):
    """Convert ``value`` to float and make sure it is a finite number."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Validate that ``value`` is a finite, non-negative number."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Validate that ``value`` is a finite, strictly positive number."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_days(value):
    """Validate a simulation length in whole days (at least one day)."""
    number = require_finite("days", value)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {value}")
    return int(number)


def require_time_step(value):
    """Validate a time step ``dt`` expressed as a fraction of a day."""
    number = require_finite("dt", value)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must lie in (0, 1] day, got {number}")
    return number


def require_initial_within_population(population, initial):
    """Check that the initial compartment counts do not exceed the population.

    ``initial`` is a mapping from a label to a count.
    """
    total = float(sum(initial.values()))
    if total > population * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartment sum {total} exceeds population N={population}")


def steps_per_day(dt):
    """Number of fixed RK4 sub-steps that make up one day."""
    dt = require_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def integrate_rk4_daily(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with classical RK4.

    Rates are per day. The returned array has shape (days + 1, n) and holds the
    state at integer days 0..days. Negative values produced by numerical error
    are clipped to zero after every day.
    """
    substeps = steps_per_day(dt)
    h = 1.0 / substeps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        trajectory[day] = y
    return trajectory
