"""Parameter validity checks, input integrity checks and result consistency checks.

Validators raise ValueError with a descriptive message on invalid input so that
callers can report the problem without crashing.
"""

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)


def _as_finite_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float after checking it is strictly positive."""
    number = _as_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float after checking it is non-negative."""
    number = _as_finite_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_probability(name, value):
    """Return ``value`` as float after checking it lies in [0, 1]."""
    number = require_non_negative(name, value)
    if number > 1:
        raise ValueError(f"{name} must not exceed 1, got {value!r}")
    return number


def require_positive_int(name, value):
    """Return ``value`` as a positive int."""
    number = require_positive(name, value)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def require_non_negative_int(name, value):
    """Return ``value`` as a non-negative int."""
    number = require_non_negative(name, value)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def check_mass_conservation(result, total, keys=("S", "E", "I", "R"), tolerance=1e-6):
    """Return the maximum relative deviation of the compartment sum from ``total``.

    A warning is logged when the deviation exceeds ``tolerance``.
    """
    arrays = [np.asarray(result[key], dtype=float) for key in keys if key in result]
    if not arrays:
        raise ValueError("result contains none of the requested compartments")
    total = require_positive("total", total)
    deviation = float(np.max(np.abs(np.sum(arrays, axis=0) - total)) / total)
    if deviation > tolerance:
        logger.warning("Mass conservation deviation %.3e exceeds %.1e", deviation, tolerance)
    return deviation


def check_arrays_valid(result, negative_tolerance=1e-6):
    """Return a list of problems (NaN/inf or clearly negative values) in ``result``."""
    problems = []
    for key, value in result.items():
        if not isinstance(value, np.ndarray):
            continue
        if not np.all(np.isfinite(value)):
            problems.append(f"{key}: non-finite values")
        elif value.size and np.min(value) < -negative_tolerance:
            problems.append(f"{key}: negative values")
    for problem in problems:
        logger.warning("Result validation: %s", problem)
    return problems
