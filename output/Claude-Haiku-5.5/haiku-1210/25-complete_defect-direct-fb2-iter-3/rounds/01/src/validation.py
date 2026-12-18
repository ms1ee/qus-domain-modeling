"""Input validation and result consistency helpers shared by all modules."""

import math

import numpy as np


def require_finite(name, value):
    """Return ``value`` as a float, raising ValueError if it is not finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as a float that is strictly greater than zero."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as a float that is greater than or equal to zero."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def require_positive_int(name, value):
    """Return ``value`` as a strictly positive integer."""
    number = require_finite(name, value)
    if number <= 0 or not float(number).is_integer():
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_population_sum(total, parts, rel_tol=1e-6):
    """Raise ValueError if the compartments in ``parts`` do not sum to ``total``."""
    part_sum = float(sum(parts.values()))
    if not math.isclose(part_sum, float(total), rel_tol=rel_tol, abs_tol=1e-6):
        detail = ", ".join(f"{k}={v}" for k, v in parts.items())
        raise ValueError(
            f"initial compartments ({detail}) sum to {part_sum}, "
            f"but the population N is {total}"
        )


def check_result_consistency(result, population, keys, rel_tol=1e-4):
    """Check a simulation result for finiteness, negativity and conservation.

    Returns a list of human-readable issue strings (empty when consistent).
    """
    issues = []
    arrays = []
    for key in keys:
        if key not in result:
            issues.append(f"missing compartment {key}")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if arr.size and np.nanmin(arr) < -rel_tol * population:
            issues.append(f"{key} has negative values")
        arrays.append(arr)
    if not arrays:
        return issues
    if len({a.shape for a in arrays}) > 1:
        issues.append("compartment arrays differ in length")
    elif all(np.all(np.isfinite(a)) for a in arrays):
        total = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > rel_tol * population:
            issues.append(
                f"population not conserved (max deviation {deviation:.4g})"
            )
    return issues
