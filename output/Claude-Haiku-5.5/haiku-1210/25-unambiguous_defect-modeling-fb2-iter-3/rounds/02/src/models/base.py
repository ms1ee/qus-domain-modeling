"""Shared configuration checks and numerical helpers for the epidemic models."""

import math
from collections.abc import Mapping

import numpy as np


def merge_config(defaults, config):
    """Return a new dict with ``defaults`` overridden by ``config``.

    Raises ValueError if ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a dictionary or None")
    merged.update(config)
    return merged


def check_number(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name, value):
    """Return ``value`` as float, rejecting negative numbers."""
    number = check_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float, rejecting zero and negative numbers."""
    number = check_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_days(value, name="days"):
    """Return ``value`` as a positive integer number of days."""
    number = check_number(name, value)
    if number < 1 or number != int(number):
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_time_step(value):
    """Validate the integration time step ``dt`` (in days)."""
    return check_positive("dt", value)


def check_compartments(total, compartments):
    """Validate initial compartment sizes against the total population."""
    values = {
        name: check_non_negative(name, val)
        for name, val in compartments.items()
    }
    total_sum = sum(values.values())
    if total_sum > total * (1 + 1e-9) + 1e-9:
        raise ValueError(
            f"initial compartments sum to {total_sum}, "
            f"exceeding population {total}"
        )
    return values


def steps_per_day(dt):
    """Number of fixed RK4 sub-steps per simulated day for step ``dt``."""
    dt = check_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivative, y0, days, dt):
    """Integrate an autonomous ODE system and sample once per day.

    Parameters
    ----------
    derivative : callable
        Function ``f(y) -> dy/dt`` returning a numpy array.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Requested step size in days. Steps are rounded so that an integer
        number of sub-steps fits in one day.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state on day k.
    """
    n_steps = steps_per_day(dt)
    h = 1.0 / n_steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_steps):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip numerical noise.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
