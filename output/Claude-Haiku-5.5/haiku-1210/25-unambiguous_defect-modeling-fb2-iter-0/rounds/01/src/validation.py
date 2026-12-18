"""Input and result validation helpers shared by the models and data pipeline.

Every check raises ``ValueError`` with a descriptive message so that callers
can report the problem instead of crashing.
"""

import math

import numpy as np


def require_finite(name, value):
    """Return ``value`` as a float, raising ValueError if it is not finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a real number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as float, requiring it to be >= 0."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, requiring it to be > 0."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_probability(name, value):
    """Return ``value`` as float, requiring it to lie in [0, 1]."""
    number = require_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def require_days(days):
    """Return the simulation length as a positive integer."""
    number = require_finite("days", days)
    if number < 1 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def require_time_step(dt):
    """Return the integration step (days), requiring 0 < dt <= 1."""
    number = require_positive("dt", dt)
    if number > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {number}")
    return number


def require_population_balance(total_population, compartments):
    """Check that all compartments are non-negative and sum to the population."""
    population = require_positive("N", total_population)
    total = 0.0
    for name, value in compartments.items():
        total += require_nonnegative(name, value)
    tolerance = max(1e-6, 1e-9 * population)
    if abs(total - population) > tolerance:
        raise ValueError(
            f"compartments sum to {total:g}, which does not match population N={population:g}"
        )
    return True


def check_series(name, values):
    """Return ``values`` as a float array, raising ValueError if empty or non-finite."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name} is empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def check_result_consistency(arrays, population, tolerance=1e-3):
    """Non-raising consistency check for simulation output.

    Returns a tuple ``(passed, message)``. The check verifies equal lengths,
    finiteness and that the compartment sum stays close to the population.
    """
    lengths = {len(np.asarray(v)) for v in arrays.values()}
    if len(lengths) != 1:
        return False, "compartment arrays have different lengths"
    stacked = np.vstack([np.asarray(v, dtype=float) for v in arrays.values()])
    if not np.all(np.isfinite(stacked)):
        return False, "non-finite values in result"
    totals = stacked.sum(axis=0)
    deviation = float(np.max(np.abs(totals - population))) / max(population, 1.0)
    if deviation > tolerance:
        return False, f"population not conserved (max relative deviation {deviation:.2e})"
    return True, "result is internally consistent"
