"""Validation helpers for parameters, inputs and simulation results.

Every helper raises ``ValueError`` with a descriptive message when a check
fails, so that callers can report problems in a uniform way.
"""

import math

import numpy as np


def require_finite(name, value):
    """Return ``value`` as float after checking that it is a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float after checking it is >= 0."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float after checking it is > 0."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_positive_int(name, value):
    """Return ``value`` as int after checking it is a positive integer."""
    number = require_finite(name, value)
    if number <= 0 or number != int(number):
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def require_fraction(name, value):
    """Return ``value`` as float after checking it lies in [0, 1]."""
    number = require_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def require_time_step(name, value):
    """Check that a time step expressed as a fraction of a day is in (0, 1]."""
    number = require_finite(name, value)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"{name} must satisfy 0 < {name} <= 1, got {value!r}")
    return number


def require_population_split(population, compartments, tol=1e-6):
    """Check that the initial compartments are non-negative and fit the population."""
    total = 0.0
    for label, value in compartments.items():
        number = require_non_negative(label, value)
        total += number
    if total > population + tol:
        raise ValueError(
            f"initial compartments sum to {total:g}, which exceeds population {population:g}"
        )
    return total


def check_result_consistency(series, population, compartments, rel_tol=1e-4):
    """Check a simulation output for finiteness, negativity and conservation.

    Returns a list of human-readable issue strings. An empty list means the
    result passed all checks.
    """
    issues = []
    present = [name for name in compartments if name in series]
    for name in present:
        arr = np.asarray(series[name], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        elif arr.size and np.min(arr) < -rel_tol * population:
            issues.append(f"{name} has negative values (min {np.min(arr):.4g})")
    if present and population > 0:
        total = sum(np.asarray(series[name], dtype=float) for name in present)
        deviation = float(np.max(np.abs(total - population))) / population
        if deviation > rel_tol:
            issues.append(f"population is not conserved (relative deviation {deviation:.3g})")
    return issues
