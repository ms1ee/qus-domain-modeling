"""Input validation and result consistency helpers shared by all modules."""

from __future__ import annotations

import math
from typing import Dict, Sequence

import numpy as np

_NUMERIC_TYPES = (int, float, np.integer, np.floating)


def require_finite_number(name: str, value) -> float:
    """Return ``value`` as float, raising ValueError if it is not a finite number."""
    if isinstance(value, bool) or not isinstance(value, _NUMERIC_TYPES):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name: str, value) -> float:
    """Validate that a number is strictly positive."""
    number = require_finite_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def require_non_negative(name: str, value) -> float:
    """Validate that a number is greater than or equal to zero."""
    number = require_finite_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def require_probability(name: str, value) -> float:
    """Validate that a number lies in the closed interval [0, 1]."""
    number = require_finite_number(name, value)
    if number < 0 or number > 1:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def _as_integer(name: str, value) -> int:
    """Convert integer-valued numbers to int, rejecting booleans and fractions."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return int(value)
    raise ValueError(f"{name} must be an integer, got {value!r}")


def require_positive_int(name: str, value) -> int:
    """Validate a strictly positive integer."""
    ivalue = _as_integer(name, value)
    if ivalue <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return ivalue


def require_non_negative_int(name: str, value) -> int:
    """Validate a non-negative integer."""
    ivalue = _as_integer(name, value)
    if ivalue < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return ivalue


def require_population_sum(total: float, parts: Dict[str, float], tol_rel: float = 1e-6) -> None:
    """Check that initial compartments are non-negative and sum to the population."""
    for name, value in parts.items():
        if value < 0:
            raise ValueError(f"initial value {name} must be >= 0, got {value}")
    total_parts = float(sum(parts.values()))
    if abs(total_parts - total) > tol_rel * max(abs(total), 1.0):
        raise ValueError(
            f"initial compartments sum to {total_parts}, but population N={total}"
        )


def check_finite_array(name: str, arr) -> np.ndarray:
    """Convert to a float array and verify all entries are finite."""
    array = np.asarray(arr, dtype=float)
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains NaN or infinite values")
    return array


def check_non_negative_array(name: str, arr, tol: float = 1e-6) -> np.ndarray:
    """Verify an array is finite and not meaningfully negative."""
    array = check_finite_array(name, arr)
    if np.any(array < -tol):
        raise ValueError(f"{name} contains negative values")
    return array


def check_conservation(total: float, arrays: Sequence[np.ndarray], tol_rel: float = 1e-3) -> bool:
    """Return True if the compartments sum to ``total`` at every time point."""
    if not arrays:
        return False
    stacked = np.sum(np.vstack([np.asarray(a, dtype=float) for a in arrays]), axis=0)
    return bool(np.all(np.abs(stacked - total) <= tol_rel * max(abs(total), 1.0)))
