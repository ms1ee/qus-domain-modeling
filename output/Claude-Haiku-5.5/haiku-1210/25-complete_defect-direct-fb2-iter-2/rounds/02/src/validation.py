"""Validation helpers for parameters, initial conditions and model outputs."""

from __future__ import annotations

import math
from numbers import Real

import numpy as np

CONSERVATION_TOL = 1e-6


def is_number(value) -> bool:
    """Return True for real, finite, non-boolean numbers."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return math.isfinite(float(value))


def check_positive(name: str, value) -> float:
    """Ensure ``value`` is a positive finite number and return it as float."""
    if not is_number(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return float(value)


def check_non_negative(name: str, value) -> float:
    """Ensure ``value`` is a non-negative finite number and return it as float."""
    if not is_number(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return float(value)


def check_probability(name: str, value) -> float:
    """Ensure ``value`` lies in [0, 1]."""
    value = check_non_negative(name, value)
    if value > 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return value


def check_positive_int(name: str, value) -> int:
    """Ensure ``value`` is a positive integer and return it as int."""
    if not is_number(value) or int(value) != value or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(value)


def check_days(days) -> int:
    """Validate a simulation length in days."""
    return check_positive_int("days", days)


def check_initial_conditions(population: float, initial: dict) -> None:
    """Check that all initial compartments are non-negative and fit the population."""
    for name, value in initial.items():
        check_non_negative(name, value)
    total = float(sum(initial.values()))
    if total > population * (1.0 + CONSERVATION_TOL) + CONSERVATION_TOL:
        raise ValueError(
            f"initial compartments sum to {total}, which exceeds the population {population}"
        )


def check_conservation(name: str, values, expected_total: float) -> float:
    """Verify a trajectory (shape (T, k)) conserves its total and stays non-negative.

    Returns the relative conservation error.

    Raises
    ------
    ValueError
        If values are non-finite, the total drifts, or compartments become negative.
    """
    array = np.asarray(values, dtype=float)
    if array.ndim != 2:
        raise ValueError(f"{name}: trajectory must be two-dimensional")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name}: model output contains non-finite values")
    scale = max(abs(float(expected_total)), 1.0)
    deviation = float(np.max(np.abs(array.sum(axis=1) - expected_total))) / scale
    if deviation > CONSERVATION_TOL:
        raise ValueError(
            f"{name}: total population not conserved (relative error {deviation:.3e})"
        )
    if array.min() < -CONSERVATION_TOL * scale:
        raise ValueError(f"{name}: negative compartment values detected")
    return deviation
