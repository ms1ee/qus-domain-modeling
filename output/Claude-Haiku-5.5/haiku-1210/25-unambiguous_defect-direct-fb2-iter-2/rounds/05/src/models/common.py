"""Shared validation helpers and the daily-output RK4 integrator for the models."""

import math
from typing import Callable, Dict

import numpy as np

SUM_TOLERANCE = 1e-6
MIN_TIME_STEP = 1e-3


def require_finite(name: str, value) -> float:
    """Convert value to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_nonnegative(name: str, value) -> float:
    """Validate a non-negative finite number."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name: str, value) -> float:
    """Validate a strictly positive finite number."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_days(days) -> int:
    """Validate the simulation length as a positive integer."""
    number = require_finite("days", days)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(number)


def require_time_step(dt) -> float:
    """Validate the time step (days), which must lie in [1e-3, 1]."""
    step = require_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {step}")
    if step < MIN_TIME_STEP:
        raise ValueError(f"dt is too small (minimum {MIN_TIME_STEP}), got {step}")
    return step


def require_population_sum(total: float, compartments: Dict[str, float]) -> None:
    """Ensure the initial compartments add up to the total population."""
    current = sum(compartments.values())
    if abs(current - total) > SUM_TOLERANCE * max(1.0, abs(total)):
        raise ValueError(
            f"initial compartments {compartments} sum to {current}, "
            f"which does not equal the population N={total}")


def rk4_daily(deriv: Callable[[np.ndarray], np.ndarray], y0, days: int,
              dt: float = 1.0) -> np.ndarray:
    """Integrate an ODE with classical RK4 and return one row per day.

    The result has shape (days + 1, n_states); row 0 is the initial state.
    Each day is split into round(1/dt) sub-steps. Compartments are clamped at
    zero to keep the numerical solution non-negative.
    """
    y = np.asarray(y0, dtype=float).copy()
    n_sub = max(1, int(round(1.0 / dt)))
    h = 1.0 / n_sub
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        out[day + 1] = y
    return out
