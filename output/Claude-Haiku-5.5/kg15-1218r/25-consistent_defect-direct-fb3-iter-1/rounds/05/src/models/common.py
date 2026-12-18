"""Shared helpers: parameter validation and fixed-step RK4 integration."""

from __future__ import annotations

import math
from typing import Callable, Mapping

import numpy as np


def _is_real(value) -> bool:
    """Return True for real numeric scalars (booleans are rejected)."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)


def check_positive(name: str, value) -> float:
    """Validate that ``value`` is a finite number strictly greater than zero."""
    if not _is_real(value) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return float(value)


def check_non_negative(name: str, value) -> float:
    """Validate that ``value`` is a finite number that is not negative."""
    if not _is_real(value) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return float(value)


def check_in_range(name: str, value, low: float, high: float) -> float:
    """Validate that ``value`` lies within the closed interval [low, high]."""
    if not _is_real(value) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not (low <= value <= high):
        raise ValueError(f"{name} is out of range [{low}, {high}], got {value!r}")
    return float(value)


def check_count(name: str, value, allow_zero: bool = False) -> int:
    """Validate that ``value`` is an integer (a positive one unless ``allow_zero``)."""
    if not _is_real(value) or not math.isfinite(value) or not float(value).is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    minimum = 0 if allow_zero else 1
    if value < minimum:
        requirement = "non-negative" if allow_zero else "a positive integer"
        raise ValueError(f"{name} must be {requirement}, got {value!r}")
    return int(value)


def check_dt(dt) -> float:
    """Validate the integration step size, which must lie in (0, 1] day."""
    if not _is_real(dt) or not math.isfinite(dt):
        raise ValueError(f"dt must be a finite number, got {dt!r}")
    if not (0 < dt <= 1):
        raise ValueError(f"dt must be in (0, 1] days (incorrect time parameter), got {dt!r}")
    return float(dt)


def check_compartments(N: float, compartments: Mapping[str, float]) -> None:
    """Check that every initial compartment is non-negative and that they sum to N."""
    for name, value in compartments.items():
        check_non_negative(name, value)
    total = float(sum(compartments.values()))
    if abs(total - N) > 1e-6 * N:
        parts = ", ".join(f"{k}={v:g}" for k, v in compartments.items())
        raise ValueError(
            f"Initial conditions must sum to N={N:g}; got {parts} (sum={total:g})"
        )


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for step size ``dt``."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs: Callable[[np.ndarray], np.ndarray], y0, days: int, dt: float,
                  nonnegative: bool = True) -> np.ndarray:
    """Integrate an autonomous ODE with fixed-step RK4.

    Returns an array of shape (days + 1, n) holding the state at each integer day.
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        if not np.all(np.isfinite(y)):
            raise FloatingPointError(
                f"Numerical instability detected on day {day}; reduce dt or check parameters"
            )
        out[day] = y
    return out
