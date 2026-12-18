"""Shared validation helpers and the fixed-step RK4 integrator used by the compartment models."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Callable, Optional

import numpy as np


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return a copy of ``defaults`` updated with the entries of ``config``.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping (dict) or None")
    merged.update(config)
    return merged


def to_float(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ValueError with ``name`` in the message."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name: str, value) -> float:
    """Validate that ``value`` is a finite, non-negative number."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_positive(name: str, value) -> float:
    """Validate that ``value`` is a finite, strictly positive number."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_days(value) -> int:
    """Validate a simulation length given in days (non-negative integer)."""
    number = to_float("days", value)
    if number < 0 or number != int(number):
        raise ValueError(f"days must be a non-negative integer, got {value!r}")
    return int(number)


def steps_per_day(dt) -> int:
    """Number of integrator sub-steps per day for a time step ``dt`` (in days)."""
    step = check_positive("dt", dt)
    return max(1, int(round(1.0 / step)))


def rk4_integrate(rhs: Callable[[np.ndarray], np.ndarray], y0, days, dt=1.0) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` with classical RK4 from day 0 to ``days``.

    Returns an array of shape (days + 1, len(y0)) sampled at integer days.
    """
    n_days = check_days(days)
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((n_days + 1, y.size))
    out[0] = y
    for day in range(n_days):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day + 1] = y
    return out
