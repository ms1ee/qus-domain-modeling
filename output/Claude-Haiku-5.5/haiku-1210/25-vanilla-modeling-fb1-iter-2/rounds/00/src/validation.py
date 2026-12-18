"""Validation helpers for model parameters, initial conditions, time settings and results.

Each check appends a human-readable message to an ``errors`` list and returns a
boolean. Messages begin with a category label so the anomaly type is explicit:
invalid type, negative value, non-positive value, out-of-range parameter,
abnormal initial condition, incorrect time parameter and abnormal population.
"""
import math
import numbers

import numpy as np

TOLERANCE = 1e-6


def is_real(value):
    """Return True for finite real numbers (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_real(name, value, errors):
    """Check that a value is a finite real number."""
    if is_real(value):
        return True
    errors.append(f"invalid type: {name}={value!r} must be a finite number")
    return False


def check_non_negative(name, value, errors):
    """Check that a parameter is a finite number >= 0."""
    if not check_real(name, value, errors):
        return False
    if value < 0:
        errors.append(f"negative value: {name}={value} must be >= 0")
        return False
    return True


def check_positive(name, value, errors):
    """Check that a parameter is a finite number > 0."""
    if not check_real(name, value, errors):
        return False
    if value <= 0:
        errors.append(f"non-positive value: {name}={value} must be > 0")
        return False
    return True


def check_range(name, value, low, high, errors):
    """Check that a parameter lies in the closed interval [low, high]."""
    if not check_real(name, value, errors):
        return False
    if not low <= value <= high:
        errors.append(f"out-of-range parameter: {name}={value} not in [{low}, {high}]")
        return False
    return True


def is_valid_population(value):
    """Return True when value is a positive integer-valued finite number."""
    return is_real(value) and float(value).is_integer() and value > 0


def check_population(population, errors):
    """Check the total population N."""
    if is_valid_population(population):
        return True
    errors.append(f"abnormal population: N={population!r} must be a positive integer")
    return False


def check_time_parameters(days, dt, errors):
    """Check the simulation horizon (days) and the time step (dt)."""
    days_ok = False
    if check_real("days", days, errors):
        if float(days).is_integer() and days >= 1:
            days_ok = True
        else:
            errors.append(f"incorrect time parameter: days={days} must be a positive integer")
    dt_ok = False
    if check_real("dt", dt, errors):
        if 0 < dt <= 1:
            dt_ok = True
        else:
            errors.append(f"incorrect time parameter: dt={dt} must lie in (0, 1]")
    return days_ok and dt_ok


def check_initial_conditions(population, initial, errors):
    """Check initial compartment counts: finite, non-negative and summing to N."""
    ok = True
    for name, value in initial.items():
        if not is_real(value):
            errors.append(f"invalid type: initial condition {name}={value!r} must be a finite number")
            ok = False
        elif value < 0:
            errors.append(f"abnormal initial condition: {name}={value} must be >= 0")
            ok = False
    if ok and is_valid_population(population):
        total = float(sum(initial.values()))
        if abs(total - population) > TOLERANCE * max(1.0, float(population)):
            names = " + ".join(initial.keys())
            errors.append(
                f"abnormal initial condition: {names} = {total:g} must equal N = {population}"
            )
            ok = False
    return ok


def raise_if_invalid(errors, model_name):
    """Raise ValueError listing all collected validation errors."""
    if errors:
        raise ValueError(f"{model_name} parameter validation failed: " + "; ".join(errors))


def check_result_consistency(result, population,
                             compartments=("S", "E", "I", "R", "Sq", "Eq", "H"),
                             tolerance=1e-3):
    """Check simulation output: finiteness, non-negativity and conservation of N.

    Returns a list of issue strings (empty when the result is consistent).
    """
    issues = []
    arrays = {key: np.asarray(result[key], dtype=float) for key in compartments if key in result}
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
            continue
        if arr.size and np.min(arr) < -tolerance * population:
            issues.append(f"{key} has negative values (min={np.min(arr):.4g})")
    if arrays and all(np.all(np.isfinite(a)) for a in arrays.values()):
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tolerance * population:
            issues.append(f"compartment sum deviates from N by up to {deviation:.4g}")
    return issues
