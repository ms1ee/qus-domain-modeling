"""Shared validation and numerical helpers for the compartmental models."""

import math

import numpy as np


def require_finite(name, value):
    """Return ``value`` as a float after checking it is a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a real number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as a float, raising ValueError if it is negative."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as a float, raising ValueError if it is not > 0."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_population(total_population, compartments):
    """Ensure initial compartments add up to the total population."""
    total = float(sum(compartments.values()))
    tolerance = 1e-6 * max(1.0, abs(total_population))
    if abs(total - total_population) > tolerance:
        raise ValueError(
            f"initial compartments sum to {total}, but N = {total_population}"
        )


def validate_time_settings(days, dt):
    """Validate the simulation length (days) and step size (dt, in days).

    Returns ``(days, dt)`` with days as int and dt as float.
    """
    days_value = require_finite("days", days)
    if days_value < 1 or not float(days_value).is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    dt_value = require_positive("dt", dt)
    if dt_value > 1:
        raise ValueError(f"dt must lie in (0, 1] days, got {dt}")
    return int(days_value), dt_value


def steps_per_day(dt):
    """Number of integration sub-steps per day for step size ``dt``."""
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(derivative, y0, days, dt, nonnegative=True):
    """Integrate dy/dt = derivative(y) with classical RK4.

    Samples the state at integer days 0..days and returns an array of shape
    (days + 1, n_states). Compartment values are clipped at zero when
    ``nonnegative`` is True, which guards against numerical undershoot.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(derivative(y), dtype=float)
            k2 = np.asarray(derivative(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(derivative(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(derivative(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise ValueError(
            "numerical integration produced non-finite values; "
            "check the model parameters"
        )
    return out
