"""Validation helpers for model parameters, time series and consistency checks."""

import math

import numpy as np

COMPARTMENT_KEYS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def require_number(name, value):
    """Convert a value to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_range(name, value, low=None, high=None):
    """Return value as float, checking optional lower and upper bounds (inclusive)."""
    number = require_number(name, value)
    if low is not None and number < low:
        raise ValueError(f"{name} must be >= {low}, got {number}")
    if high is not None and number > high:
        raise ValueError(f"{name} must be <= {high}, got {number}")
    return number


def require_time_step(dt):
    """Check that the integration step (fraction of a day) lies in (0, 1]."""
    step = require_number("dt", dt)
    if not 0 < step <= 1:
        raise ValueError(f"dt must be in (0, 1], got {step}")
    return step


def require_days(days):
    """Check that the simulation length is a positive integer and return it as int."""
    value = require_number("days", days)
    if value < 1 or not float(value).is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(value)


def require_initial_total(population, values):
    """Check that the initial compartment sizes do not exceed the population."""
    total = float(sum(values))
    if total > population * (1 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {total}, exceeding population {population}"
        )
    return total


def check_series(name, series):
    """Return a list of issue descriptions for a numeric series (empty if clean)."""
    arr = np.asarray(series, dtype=float)
    issues = []
    if arr.size == 0:
        issues.append(f"{name}: empty series")
    elif not np.all(np.isfinite(arr)):
        issues.append(f"{name}: contains non-finite values")
    elif np.any(arr < -1e-6):
        issues.append(f"{name}: contains negative values")
    return issues


def check_result_consistency(result, population=None, rtol=1e-3):
    """Check a simulation result dictionary for finiteness, length and mass conservation.

    Args:
        result: dict mapping compartment names to arrays.
        population: expected total population, or None to skip the mass check.
        rtol: relative tolerance for the total-mass check.

    Returns:
        list of issue strings; empty when the result is consistent.
    """
    keys = [k for k in COMPARTMENT_KEYS if k in result]
    if not keys:
        return ["no compartment arrays found"]
    issues = []
    lengths = {len(np.asarray(result[k])) for k in keys}
    if len(lengths) != 1:
        return ["compartment arrays have different lengths"]
    for key in keys:
        issues.extend(check_series(key, result[key]))
    if issues or population is None:
        return issues
    total = sum(np.asarray(result[k], dtype=float) for k in keys)
    max_dev = float(np.max(np.abs(total - population)))
    if max_dev / float(population) > rtol:
        issues.append(f"total population not conserved (max deviation {max_dev:.4g})")
    return issues
