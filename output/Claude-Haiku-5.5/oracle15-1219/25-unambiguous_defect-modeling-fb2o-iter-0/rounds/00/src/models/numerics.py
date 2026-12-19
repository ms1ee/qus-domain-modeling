"""Shared numerical helpers: parameter validation, config merging and RK4."""

from __future__ import annotations

import math
from typing import Callable, Mapping, Optional

import numpy as np


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return ``defaults`` overridden by the non-None entries of ``config``.

    Args:
        defaults: default parameter mapping.
        config: user supplied mapping or None.

    Raises:
        ValueError: if ``config`` is neither a mapping nor None.
    """
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    for key, value in config.items():
        if value is not None:
            merged[key] = value
    return merged


def check_number(name: str, value, minimum: Optional[float] = None,
                 strict: bool = False) -> float:
    """Convert ``value`` to a finite float and check its lower bound.

    Args:
        name: parameter name used in error messages.
        value: value to validate.
        minimum: optional lower bound.
        strict: if True the value must be strictly greater than ``minimum``.

    Returns:
        The value as a float.

    Raises:
        ValueError: if the value is non-numeric, non-finite or out of range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and number <= minimum:
            raise ValueError(f"{name} must be > {minimum}, got {number}")
        if not strict and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number}")
    return number


def check_days(days) -> int:
    """Validate a non-negative integer number of days."""
    value = check_number("days", days, 0.0)
    if not float(value).is_integer():
        raise ValueError(f"days must be an integer, got {days!r}")
    return int(value)


def check_total(total: float, parts: Mapping) -> None:
    """Check that the initial compartment values sum to the population.

    Raises:
        ValueError: if the sum differs from ``total``.
    """
    current = float(sum(parts.values()))
    if abs(current - total) > 1e-6 * max(1.0, abs(total)):
        raise ValueError(
            f"initial values {dict(parts)} sum to {current:g}, "
            f"which must equal N={total:g}")


def steps_per_day(dt: float) -> int:
    """Number of fixed RK4 sub-steps used per simulated day."""
    check_number("dt", dt, 0.0, strict=True)
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivative: Callable[[np.ndarray], np.ndarray], y0,
                  days: int, dt: float = 1.0) -> np.ndarray:
    """Integrate ``dy/dt = derivative(y)`` with fixed-step RK4.

    The state is sampled once per day, so the returned array has shape
    ``(days + 1, n_states)``. Negative values produced by round-off are
    clipped to zero.

    Args:
        derivative: function returning the time derivative of the state.
        y0: initial state vector.
        days: number of simulated days.
        dt: time step in days (sub-steps = round(1/dt), at least one).

    Returns:
        Array of daily states including day 0.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
