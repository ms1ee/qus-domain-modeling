"""Shared numerical helpers and parameter validation for the models."""

import numpy as np


def merge_config(defaults, overrides):
    """Return a copy of ``defaults`` updated with ``overrides`` (None means no overrides)."""
    if overrides is None:
        return dict(defaults)
    if not isinstance(overrides, dict):
        raise ValueError(f"config must be a dict or None, got {type(overrides).__name__}")
    merged = dict(defaults)
    merged.update(overrides)
    return merged


def check_nonnegative(name, value):
    """Return ``value`` as float; raise ValueError unless it is a finite number >= 0."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not np.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float; raise ValueError unless it is a finite number > 0."""
    number = check_nonnegative(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_int(name, value, minimum=0):
    """Return ``value`` as int; raise ValueError unless it is an integer >= ``minimum``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc
    if not np.isfinite(number) or not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if int(number) < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value!r}")
    return int(number)


def validate_days(days):
    """Return the simulation length in days as a positive int."""
    return check_int("days", days, minimum=1)


def check_population_total(total, population, label):
    """Raise ValueError if the compartments do not add up to the total population."""
    tolerance = max(1e-6, 1e-9 * population)
    if abs(total - population) > tolerance:
        raise ValueError(
            f"{label}: compartments sum to {total}, but N = {population}"
        )


def steps_per_day(dt):
    """Number of Runge-Kutta sub-steps per simulated day for the time step ``dt``."""
    dt = check_positive("dt", dt)
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(deriv, y0, days, dt=1.0):
    """Integrate dy/dt = deriv(y) with classical RK4.

    Returns an array of shape (days + 1, len(y0)) sampled at every integer day,
    starting with the initial state at day 0.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day] = y
    return out
