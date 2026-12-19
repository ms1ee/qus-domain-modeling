"""Shared helpers: parameter validation, configuration merging and RK4 integration."""

import math

import numpy as np


def build_config(defaults, config):
    """Return a new dict with ``config`` merged over ``defaults``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"configuration must be a dict, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_number(name, value, minimum=None, strict=False):
    """Convert ``value`` to a finite float and check its lower bound."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and number <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {number}")
        if not strict and number < minimum:
            raise ValueError(f"{name} must be at least {minimum}, got {number}")
    return number


def require_integer(name, value, minimum=None):
    """Convert ``value`` to an integer-valued int and check its lower bound."""
    number = require_number(name, value, minimum)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def require_split(population, compartments):
    """Check that the initial compartments add up to the population size."""
    total = float(sum(compartments.values()))
    if abs(total - population) > 1e-6 * max(1.0, population):
        raise ValueError(
            f"initial compartments {compartments} sum to {total}, but N = {population}"
        )


def steps_per_day(dt):
    """Number of integration sub-steps per day for a step size ``dt`` (days).

    The effective step is 1/steps_per_day, so dt is rounded to 1/k.
    """
    dt = require_number("dt", dt, 0, strict=True)
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs, y0, days, dt=1.0):
    """Integrate ``dy/dt = rhs(y)`` with classical RK4 and return daily samples.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    Compartments are clipped at zero to keep them non-negative.
    """
    days = require_integer("days", days, 1)
    spd = steps_per_day(dt)
    h = 1.0 / spd
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((days + 1, y.size))
    traj[0] = y
    for day in range(days):
        for _ in range(spd):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        traj[day + 1] = y
    return traj


def safe_inverse(x):
    """Return 1/x, or infinity when x is zero."""
    return math.inf if x == 0 else 1.0 / x
