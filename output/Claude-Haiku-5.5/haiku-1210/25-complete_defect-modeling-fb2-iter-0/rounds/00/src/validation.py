"""Input validation helpers shared by all modules.

Every validator raises ``ValueError`` with a descriptive message when the
input is invalid, and returns the validated (converted) value otherwise.
"""

import math

import numpy as np


def _as_finite_float(name, value):
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got a boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float after checking that it is strictly positive."""
    number = _as_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_non_negative(name, value):
    """Return ``value`` as float after checking that it is >= 0."""
    number = _as_finite_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_probability(name, value):
    """Return ``value`` as float after checking that it lies in [0, 1]."""
    number = _as_finite_float(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def check_positive_int(name, value):
    """Return ``value`` as int after checking that it is a positive integer."""
    number = _as_finite_float(name, value)
    if number <= 0 or not number.is_integer():
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_time_step(dt):
    """Validate the integration step (in days): 0 < dt <= 1."""
    dt = check_positive("dt", dt)
    if dt > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    return dt


def check_population(total_population, compartments):
    """Check that all compartments are non-negative and sum to the population.

    Args:
        total_population: Total population N.
        compartments: Mapping from compartment name to initial count.

    Returns:
        float: The validated population size.

    Raises:
        ValueError: If a compartment is negative or the sum differs from N.
    """
    population = check_positive("N", total_population)
    total = 0.0
    for name, value in compartments.items():
        total += check_non_negative(name, value)
    if abs(total - population) > 1e-6 * max(1.0, population):
        raise ValueError(
            f"compartments sum to {total}, which does not match N={population}"
        )
    return population


def check_finite_array(name, array):
    """Return ``array`` as a float numpy array after checking it is finite and non-empty."""
    arr = np.asarray(array, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name} must not be empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr
