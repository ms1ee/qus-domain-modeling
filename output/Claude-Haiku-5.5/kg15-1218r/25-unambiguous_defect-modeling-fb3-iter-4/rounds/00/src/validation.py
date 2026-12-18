"""Validation helpers shared by models, data processing and reporting.

All parameter errors are reported by raising ``ValueError`` with a message
that names the offending parameter.
"""

from __future__ import annotations

import math
from typing import Mapping

import numpy as np


def to_finite_float(value, name: str) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a real number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(value, name: str) -> float:
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = to_finite_float(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {number}")
    return number


def require_nonnegative(value, name: str) -> float:
    """Return ``value`` as float, requiring it to be >= 0."""
    number = to_finite_float(value, name)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    return number


def require_positive_int(value, name: str) -> int:
    """Return ``value`` as a strictly positive integer."""
    number = to_finite_float(value, name)
    if number <= 0 or not number.is_integer():
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def require_nonnegative_int(value, name: str) -> int:
    """Return ``value`` as a non-negative integer."""
    number = to_finite_float(value, name)
    if number < 0 or not number.is_integer():
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return int(number)


def require_time_step(dt) -> float:
    """Validate a time step expressed in days (0 < dt <= 1)."""
    step = require_positive(dt, "dt")
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {step}")
    return step


def steps_per_day(dt) -> int:
    """Number of integration sub-steps per simulated day for time step ``dt``."""
    step = require_time_step(dt)
    return max(1, int(round(1.0 / step)))


def validate_initial_conditions(population: float, counts: Mapping[str, float]) -> None:
    """Check that all initial compartment counts are >= 0 and sum to at most N."""
    total = 0.0
    for label, value in counts.items():
        total += require_nonnegative(value, label)
    if total > population + 1e-9:
        raise ValueError(
            f"initial compartments sum to {total}, exceeding population {population}"
        )


def check_population_balance(compartments: Mapping[str, np.ndarray],
                             population: float, rel_tol: float = 1e-6) -> bool:
    """Return True when the compartments sum to the population at every time point."""
    arrays = [np.asarray(v, dtype=float) for v in compartments.values()]
    total = np.sum(arrays, axis=0)
    tolerance = rel_tol * max(population, 1.0) + 1e-6
    return bool(np.all(np.abs(total - population) <= tolerance))


def check_finite(arrays: Mapping[str, np.ndarray]) -> bool:
    """Return True when every array contains only finite values."""
    return all(bool(np.all(np.isfinite(np.asarray(a, dtype=float))))
               for a in arrays.values())


def check_nonnegative(arrays: Mapping[str, np.ndarray]) -> bool:
    """Return True when every array is non-negative (within a small tolerance)."""
    return all(bool(np.all(np.asarray(a, dtype=float) >= -1e-9))
               for a in arrays.values())
