"""Parameter, initial-condition, time-parameter and result validation helpers.

The helpers raise ``ValueError`` with a specific message so that callers can
report exactly which parameter is abnormal.
"""

import math

import numpy as np

_NUMERIC_TYPES = (int, float, np.integer, np.floating)


def require_number(name, value):
    """Ensure ``value`` is a finite real number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, _NUMERIC_TYPES):
        raise ValueError(f"invalid parameter type: {name} must be a number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"invalid parameter value: {name} must be finite, got {number}")
    return number


def require_nonnegative(name, value):
    """Ensure ``value`` is a non-negative number."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"negative value: {name} must be non-negative, got {number}")
    return number


def require_rate(name, value, upper):
    """Ensure ``value`` is a non-negative rate not exceeding ``upper``."""
    number = require_nonnegative(name, value)
    if number > upper:
        raise ValueError(f"out-of-range parameter: {name}={number} exceeds the upper bound {upper}")
    return number


def check_population(value, name="population N"):
    """Ensure the total population is a positive number."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"abnormal population value: {name} must be positive, got {number}")
    return number


def check_initial_conditions(N, initial):
    """Check that every initial compartment is non-negative and they sum to N.

    Parameters
    ----------
    N : float
        Total population.
    initial : dict
        Mapping of compartment name -> initial count.
    """
    total = 0.0
    for name, value in initial.items():
        number = require_number(name, value)
        if number < 0:
            raise ValueError(f"abnormal initial condition: {name} must be non-negative, got {number}")
        total += number
    if abs(total - N) > 1e-6 * max(1.0, N):
        raise ValueError(
            f"abnormal initial condition: initial compartments sum to {total}, but N={N}"
        )
    return total


def check_time_parameters(days, dt):
    """Validate the simulation length and step size.

    Returns
    -------
    tuple
        (days as int, dt as float)
    """
    days_value = require_number("days", days)
    if days_value <= 0 or not days_value.is_integer():
        raise ValueError(f"incorrect time parameter: days must be a positive integer, got {days}")
    dt_value = require_number("dt", dt)
    if dt_value <= 0 or dt_value > 1:
        raise ValueError(f"incorrect time parameter: dt must satisfy 0 < dt <= 1 day, got {dt}")
    return int(days_value), dt_value


def check_result_consistency(result, N, keys):
    """Return a list of human-readable consistency problems in a simulation result.

    Checks for non-finite values, negative compartments and violation of
    population conservation (sum of the given compartments equals N).
    """
    issues = []
    arrays = []
    for key in keys:
        arr = np.asarray(result[key], dtype=float)
        arrays.append(arr)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key}: contains non-finite values")
        if arr.size and arr.min() < -1e-6 * max(1.0, N):
            issues.append(f"{key}: negative values (min={arr.min():.6g})")
    if arrays:
        total = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(total - N)))
        if deviation > 1e-4 * max(1.0, N):
            issues.append(f"population not conserved: max deviation {deviation:.6g}")
    return issues
