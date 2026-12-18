"""Shared numerical helpers and parameter checks used by the epidemic models."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Callable, Optional, Sequence

import numpy as np


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return ``defaults`` overridden by the entries of ``config``.

    ``config=None`` means "use the defaults".
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def to_finite_float(name: str, value) -> float:
    """Convert ``value`` to a finite float, raising ValueError with a clear message."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got boolean {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name: str, value) -> float:
    """Return ``value`` as float after checking that it is >= 0."""
    number = to_finite_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name: str, value) -> float:
    """Return ``value`` as float after checking that it is > 0."""
    number = to_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_days(value) -> int:
    """Return the number of simulation days as an int (must be a positive integer)."""
    number = to_finite_float("days", value)
    if number <= 0 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {value!r}")
    return int(number)


def check_dt(value) -> float:
    """Return the time step as float (must lie in (0, 1])."""
    number = to_finite_float("dt", value)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must be in (0, 1], got {value!r}")
    return number


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for time step ``dt``."""
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(
    derivatives: Callable[[np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and sample it once per day.

    The effective sub-step is ``1 / round(1 / dt)`` days so that every integer
    day is hit exactly. States are clipped at zero to keep compartments
    non-negative.

    Returns an array of shape ``(days + 1, len(y0))``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    state = np.asarray(y0, dtype=float).copy()
    trajectory = np.zeros((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = derivatives(state)
            k2 = derivatives(state + 0.5 * h * k1)
            k3 = derivatives(state + 0.5 * h * k2)
            k4 = derivatives(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory
