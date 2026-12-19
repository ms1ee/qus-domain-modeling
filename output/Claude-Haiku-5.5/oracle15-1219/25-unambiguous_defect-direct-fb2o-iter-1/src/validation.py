"""Parameter validation and result consistency checks.

Every validator raises ``ValueError`` with a descriptive message when the
input is invalid, so callers can report the problem without crashing.
"""

import math

import numpy as np

COMPARTMENT_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def check_finite(name, value):
    """Return ``value`` as a float after checking it is a finite real number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a real number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float, requiring it to be strictly positive."""
    number = check_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Return ``value`` as float, requiring it to be zero or positive."""
    number = check_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_probability(name, value):
    """Return ``value`` as float, requiring it to lie in [0, 1]."""
    number = check_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def check_positive_int(name, value):
    """Return ``value`` as int, requiring a whole number >= 1."""
    number = check_finite(name, value)
    if number < 1 or not number.is_integer():
        raise ValueError(f"{name} must be a whole number >= 1, got {value!r}")
    return int(number)


def check_population_sum(population, parts, tol=1e-6):
    """Check that the compartment values in ``parts`` add up to ``population``."""
    total = float(sum(parts.values()))
    if abs(total - population) > tol * max(population, 1.0):
        raise ValueError(
            f"compartments sum to {total:g}, but total population N={population:g}"
        )


def find_result_issues(result, population=None, tol=1e-3):
    """Return a list of human-readable consistency problems in a result dict.

    Checks performed:
      * every compartment array contains only finite values;
      * no compartment is meaningfully negative;
      * when ``population`` is given, the compartments sum to it at each time.
    """
    issues = []
    present = [key for key in COMPARTMENT_KEYS if key in result]
    for key in present:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        scale = max(float(population or 1.0), 1.0)
        if values.size and float(np.nanmin(values)) < -tol * scale:
            issues.append(f"{key} has negative values (min {np.nanmin(values):.4g})")
    if population and present:
        total = sum(np.asarray(result[key], dtype=float) for key in present)
        deviation = float(np.nanmax(np.abs(total - population)))
        if deviation > tol * population:
            issues.append(
                f"population not conserved (max deviation {deviation:.4g})"
            )
    return issues
