"""Validation helpers for model parameters, initial conditions, time settings and results.

Parameter checks raise ``ValueError`` with a descriptive message when an anomaly is
detected.  Result checks return a list of human-readable issues instead of raising.
"""

import math
from numbers import Real

import numpy as np

MAX_RATE = 100.0  # upper bound for per-day rates (out-of-range guard)


def require_finite_number(name, value):
    """Return ``value`` as float after checking it is a finite real number."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__} ({value!r})")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {number}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float after checking it is >= 0."""
    number = require_finite_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got negative value {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float after checking it is > 0."""
    number = require_finite_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_rate(name, value, upper=MAX_RATE):
    """Return a rate after checking it is in the range [0, upper]."""
    number = require_non_negative(name, value)
    if number > upper:
        raise ValueError(f"{name}={number} is out of range [0, {upper}]")
    return number


def require_probability(name, value):
    """Return ``value`` after checking it lies in [0, 1]."""
    number = require_finite_number(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def validate_population(population):
    """Check the total population size N (abnormal population values)."""
    number = require_positive("population N", population)
    if number < 1:
        raise ValueError(f"abnormal population value: N={number} must be at least 1")
    return number


def validate_time_parameters(days, dt):
    """Check the simulation length (positive integer) and time step (0 < dt <= 1)."""
    day_count = require_finite_number("simulation days", days)
    if day_count <= 0 or day_count != int(day_count):
        raise ValueError(
            "incorrect time parameter: simulation days must be a positive integer, "
            f"got {days}"
        )
    step = require_finite_number("time step dt", dt)
    if not 0.0 < step <= 1.0:
        raise ValueError(
            f"incorrect time parameter: time step dt must satisfy 0 < dt <= 1, got {step}"
        )
    return int(day_count), step


def validate_initial_conditions(population, compartments):
    """Check that initial compartments are non-negative and sum to the population."""
    total = 0.0
    for name, value in compartments.items():
        number = require_finite_number(name, value)
        if number < 0:
            raise ValueError(f"abnormal initial condition: {name}={number} is negative")
        total += number
    if abs(total - population) > 1e-6 * max(1.0, population):
        names = " + ".join(compartments.keys())
        raise ValueError(
            f"abnormal initial conditions: {names} = {total:g} must equal N = {population:g}"
        )


def check_result_consistency(result, population, keys, tol=1e-6):
    """Check a result dictionary for finiteness, non-negativity and population conservation.

    Returns a list of issue strings; an empty list means the result is consistent.
    """
    issues = []
    arrays = {}
    for key in keys:
        if key not in result:
            issues.append(f"missing result key '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        arrays[key] = arr
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if arr.size and arr.min() < -tol * max(1.0, population):
            issues.append(f"{key} has negative values (min={arr.min():.4g})")
    if arrays:
        lengths = {arr.shape[0] for arr in arrays.values()}
        if len(lengths) > 1:
            issues.append("compartment arrays have different lengths")
        else:
            total = sum(arrays.values())
            deviation = float(np.max(np.abs(total - population)))
            if deviation > tol * max(1.0, population):
                issues.append(f"population not conserved: max deviation {deviation:.4g}")
    return issues
