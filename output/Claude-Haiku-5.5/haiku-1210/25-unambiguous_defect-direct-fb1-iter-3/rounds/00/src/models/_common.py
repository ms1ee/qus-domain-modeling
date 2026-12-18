"""Shared helpers for the epidemic models: validation and fixed-step integration."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return ``defaults`` updated with the user supplied ``config``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def as_number(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Validate that a value is a finite number >= 0."""
    number = as_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def check_positive(name, value):
    """Validate that a value is a finite number > 0."""
    number = as_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def check_recovery_rate(value):
    """Validate a recovery rate; zero is rejected because R0 becomes undefined."""
    number = as_number("gamma", value)
    if number <= 0:
        raise ValueError(
            f"gamma (recovery rate) must be > 0, got {value!r}; a zero "
            "recovery rate gives an undefined basic reproduction number")
    return number


def check_days(days):
    """Validate the simulation length as a positive integer."""
    number = as_number("days", days)
    if number < 1 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def check_dt(dt):
    """Validate the time step, which must satisfy 0 < dt <= 1 day."""
    value = as_number("dt", dt)
    if not 0.0 < value <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt!r}")
    return value


def check_population(population, compartments):
    """Check that non-negative compartments do not exceed the population."""
    total = 0.0
    for name, value in compartments.items():
        total += check_nonnegative(name, value)
    if total > population * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {total:g}, which exceeds N={population:g}")


def steps_per_day(dt):
    """Number of RK4 sub-steps per day for a requested time step ``dt``."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(t, y)`` with fixed-step RK4.

    The step size is 1/round(1/dt) days so that every day is an exact number
    of steps. Values are sampled at each integer day.

    Returns an array of shape (days + 1, len(y0)).
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(days):
        for _ in range(n_sub):
            k1 = rhs(t, y)
            k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            t += h
        # Compartments are counts, so negative values from round-off are clipped.
        y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
