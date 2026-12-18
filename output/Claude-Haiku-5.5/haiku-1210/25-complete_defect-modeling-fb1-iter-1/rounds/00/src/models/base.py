"""Shared helpers for the compartmental models: parameter checks and RK4 integration."""

from __future__ import annotations

import math
from typing import Callable, Mapping, Optional

import numpy as np


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return a new dict where values in ``config`` override ``defaults``.

    ``config=None`` returns the defaults unchanged.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping or None")
    merged.update(config)
    return merged


def as_number(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got a boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value) -> float:
    """Return ``value`` as float, raising ValueError when it is negative."""
    number = as_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name: str, value) -> float:
    """Return ``value`` as float, raising ValueError when it is not positive."""
    number = as_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_population(name: str, value) -> int:
    """Return a positive integer population size."""
    number = require_positive(name, value)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def require_days(value) -> int:
    """Return a positive integer number of simulated days."""
    number = as_number("days", value)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {value!r}")
    return int(number)


def require_dt(value) -> float:
    """Return the integration step size in days; it must satisfy 0 < dt <= 1."""
    number = as_number("dt", value)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {value!r}")
    return number


def steps_per_day(dt: float) -> int:
    """Number of RK4 sub-steps per simulated day for step size ``dt``."""
    return max(1, int(round(1.0 / require_dt(dt))))


def check_population_balance(total: float, population: float, label: str) -> None:
    """Raise ValueError when the compartments do not add up to the population."""
    tolerance = 1e-6 * max(1.0, float(population))
    if abs(float(total) - float(population)) > tolerance:
        raise ValueError(
            f"{label}: compartments sum to {total}, expected N = {population}"
        )


def rk4_integrate(
    deriv: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate ``dy/dt = deriv(y)`` with classical RK4.

    Returns an array of shape (days + 1, len(y0)) holding the state at the
    end of each day, starting with the initial state at day 0. Compartment
    values are clipped at zero to keep the numerics physically meaningful.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.asarray(y0, dtype=float).copy()
    if state.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    trajectory = np.zeros((days + 1, state.size))
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(state)
            k2 = deriv(state + 0.5 * h * k1)
            k3 = deriv(state + 0.5 * h * k2)
            k4 = deriv(state + h * k3)
            state = np.maximum(state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        trajectory[day] = state
    return trajectory
