"""Shared helpers for the epidemic models.

Provides configuration merging, parameter validation and a fixed-step
fourth-order Runge-Kutta integrator used by the compartmental models.
"""

import math
import numbers

import numpy as np


def merge_config(defaults, config, s_key=None, init_keys=()):
    """Return a configuration dictionary in which ``config`` overrides ``defaults``.

    When ``s_key`` is given and the user supplied ``N`` but not ``s_key``, the
    susceptible count is derived as ``N`` minus the sum of the initial
    compartments listed in ``init_keys`` so that the population stays closed.

    Raises:
        ValueError: if ``config`` is neither a dictionary nor None.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    if s_key is not None and s_key not in config and "N" in config:
        population = as_number("N", config["N"])
        merged[s_key] = population - sum(as_number(k, merged[k]) for k in init_keys)
    return merged


def as_number(name, value):
    """Validate that ``value`` is a finite real number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number}")
    return number


def check_positive(name, value):
    """Validate a strictly positive number."""
    number = as_number(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_non_negative(name, value):
    """Validate a non-negative number."""
    number = as_number(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_int(name, value, minimum=1):
    """Validate an integer no smaller than ``minimum``."""
    number = as_number(name, value)
    if number != int(number) or int(number) < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def check_dt(dt):
    """Validate a time step in days, which must lie in (0, 1]."""
    number = as_number("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must lie in (0, 1], got {number}")
    return number


def check_population_balance(label, values, population):
    """Check that the compartments in ``values`` add up to the population."""
    total = sum(as_number(label, v) for v in values)
    if abs(total - population) > 1e-6 * max(1.0, population):
        raise ValueError(f"{label} must sum to N={population}, got {total}")


def steps_per_day(dt):
    """Number of integration sub-steps per day for a step size ``dt``."""
    return max(1, int(round(1.0 / check_dt(dt))))


def rk4_integrate(rhs, y0, days, dt=1.0):
    """Integrate ``dy/dt = rhs(y)`` with classical RK4 and record daily values.

    Args:
        rhs: callable taking the state vector and returning the derivative.
        y0: initial state.
        days: number of days to integrate.
        dt: step size in days (the day is split into round(1/dt) sub-steps).

    Returns:
        numpy array of shape (days + 1, dim); row k is the state on day k.

    Raises:
        RuntimeError: if the solution becomes non-finite.
    """
    days = int(days)
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps):
            k1 = np.asarray(rhs(y), dtype=float)
            k2 = np.asarray(rhs(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(rhs(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(rhs(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        if not np.all(np.isfinite(y)):
            raise RuntimeError(f"numerical instability detected on day {day + 1}")
        out[day + 1] = y
    return out
