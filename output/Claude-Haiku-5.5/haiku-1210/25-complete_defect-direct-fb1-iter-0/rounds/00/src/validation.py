"""Validation helpers for parameters, input data and result consistency."""

import logging
import math

import numpy as np

logger = logging.getLogger(__name__)


def require_finite(name, value):
    """Return value as float or raise ValueError if it is not a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Ensure value is a finite number strictly greater than zero."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_nonnegative(name, value):
    """Ensure value is a finite number greater than or equal to zero."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_probability(name, value):
    """Ensure value lies within the closed interval [0, 1]."""
    number = require_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def require_int_at_least(name, value, minimum):
    """Ensure value is an integer no smaller than minimum and return it as int."""
    number = require_finite(name, value)
    if not float(number).is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if int(number) < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {int(number)}")
    return int(number)


def require_sum(name, parts, total, tol=1e-6):
    """Ensure that the components in parts add up to total (population conservation)."""
    total_value = require_finite(name, total)
    actual = sum(require_finite(key, val) for key, val in parts.items())
    if abs(actual - total_value) > tol * max(1.0, abs(total_value)):
        raise ValueError(
            f"{name}: components sum to {actual}, expected {total_value}"
        )


def check_finite(array):
    """Return True if all entries of array are finite."""
    return bool(np.all(np.isfinite(np.asarray(array, dtype=float))))


def check_mass_conservation(arrays, total, tol=1e-6):
    """Return True if, at every time point, the compartments sum to total."""
    if not arrays:
        return False
    stacked = np.sum([np.asarray(v, dtype=float) for v in arrays.values()], axis=0)
    return bool(np.max(np.abs(stacked - total)) <= tol * max(1.0, abs(total)))


def check_monotonic(array, name, non_decreasing=True):
    """Warn and return False if a cumulative series is not monotone."""
    diffs = np.diff(np.asarray(array, dtype=float))
    ok = bool(np.all(diffs >= -1e-9)) if non_decreasing else bool(np.all(diffs <= 1e-9))
    if not ok:
        logger.warning("Series %s is not monotone", name)
    return ok


def sanitize_series(array, name):
    """Replace non-finite values by interpolation and clip negative values to zero."""
    values = np.asarray(array, dtype=float).copy()
    bad = ~np.isfinite(values)
    if bad.any():
        good = ~bad
        if not good.any():
            raise ValueError(f"Series {name} contains no finite values")
        idx = np.arange(len(values))
        values[bad] = np.interp(idx[bad], idx[good], values[good])
        logger.warning("Series %s: %d non-finite values interpolated", name, int(bad.sum()))
    if np.any(values < 0):
        logger.warning("Series %s: negative values clipped to zero", name)
        values = np.clip(values, 0.0, None)
    return values
