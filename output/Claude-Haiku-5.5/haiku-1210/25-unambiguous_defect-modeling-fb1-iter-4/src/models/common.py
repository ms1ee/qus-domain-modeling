"""Shared validation and numerical helpers used by all epidemic models."""

from __future__ import annotations

import math
from typing import Callable

import numpy as np


def to_float(name: str, value) -> float:
    """Convert a value to a finite float or raise ValueError with a clear message."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name: str, value) -> float:
    """Validate that a parameter is finite and non-negative."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_positive(name: str, value) -> float:
    """Validate that a parameter is finite and strictly positive."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_days(days) -> int:
    """Validate the number of simulated days (integer >= 1)."""
    if isinstance(days, bool) or not isinstance(days, (int, np.integer)):
        raise ValueError(f"days must be an integer, got {days!r}")
    if days < 1:
        raise ValueError(f"days must be at least 1, got {days}")
    return int(days)


def check_dt(dt) -> float:
    """Validate the integration step (in days); it must lie in (0, 1]."""
    value = check_positive("dt", dt)
    if value > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value}")
    return value


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    deriv: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an autonomous ODE system with classical RK4.

    Returns an array of shape (days + 1, n_states) containing the state at
    every integer day, starting with the initial condition at day 0.
    Compartments are clipped at zero after each simulated day to avoid
    small negative values produced by numerical round-off.
    """
    n_steps = steps_per_day(dt)
    h = 1.0 / n_steps
    y = np.asarray(y0, dtype=float).copy()
    history = np.empty((days + 1, y.size))
    history[0] = y
    for day in range(1, days + 1):
        for _ in range(n_steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.clip(np.nan_to_num(y), 0.0, None)
        history[day] = y
    return history
