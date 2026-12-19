"""Shared numerical utilities: parameter validation and an RK4 integrator."""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np


def require_nonnegative(name: str, value) -> float:
    """Return ``value`` as a float after checking it is finite and >= 0."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a finite non-negative number, got {value!r}")
    return number


def require_positive(name: str, value) -> float:
    """Return ``value`` as a float after checking it is finite and > 0."""
    number = require_nonnegative(name, value)
    if number == 0:
        raise ValueError(f"{name} must be strictly positive, got {value!r}")
    return number


def require_days(days) -> int:
    """Validate a positive whole number of simulation days."""
    number = require_positive("days", days)
    if int(number) != number:
        raise ValueError(f"days must be a whole number, got {days!r}")
    return int(number)


def require_dt(dt) -> float:
    """Validate a time step in days (0 < dt <= 1)."""
    number = require_positive("dt", dt)
    if number > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return number


def check_population_sum(population, compartments: Mapping) -> None:
    """Raise ValueError when initial compartments do not add up to N."""
    total = sum(float(v) for v in compartments.values())
    if abs(total - population) > 1e-6 * max(population, 1):
        raise ValueError(
            f"initial compartments sum to {total}, but population N is {population}")


def merge_config(defaults: Mapping, config) -> dict:
    """Return a new dictionary with ``config`` values overriding ``defaults``."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping of parameter names to values")
    merged.update(config)
    return merged


def rk4_integrate(deriv, y0, days: int, dt: float) -> np.ndarray:
    """Integrate dy/dt = deriv(y) with fixed-step RK4.

    ``dt`` is the step size in days; the integrator uses round(1/dt) substeps
    per day. Returns an array of shape (days + 1, n) with one row per day.
    Non-negativity is enforced after each step because all compartments are
    population counts.
    """
    n_sub = max(1, int(round(1.0 / dt)))
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(y)):
        raise ValueError("initial state contains non-finite values")
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
