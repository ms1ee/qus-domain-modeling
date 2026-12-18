"""Reusable parameter validation helpers for all epidemic models.

Every helper raises ValueError with a specific, human-readable message so that
invalid parameters are reported instead of crashing the simulation.
"""

import math
import numbers


def check_numeric(name, value):
    """Ensure the value is a finite real number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a numeric value, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value}")
    return value


def check_non_negative(name, value):
    """Ensure the value is a finite number that is zero or positive."""
    value = check_numeric(name, value)
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value} (negative values are not allowed)")
    return value


def check_positive(name, value):
    """Ensure the value is a finite number strictly greater than zero."""
    value = check_numeric(name, value)
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return value


def check_range(name, value, low, high):
    """Ensure the value lies in the closed interval [low, high]."""
    value = check_numeric(name, value)
    if value < low or value > high:
        raise ValueError(f"{name}={value} is out of the valid range [{low}, {high}]")
    return value


def check_population(total_population, compartments):
    """Check the population size and the initial compartment values.

    Args:
        total_population: total population N (must be positive).
        compartments: dict mapping names (e.g. "S0") to initial counts.

    Raises:
        ValueError: for an abnormal population or inconsistent initial conditions.
    """
    total = check_positive("Total population N", total_population)
    for name, value in compartments.items():
        check_non_negative(f"Initial {name}", value)
    summed = float(sum(compartments.values()))
    if abs(summed - total) > 1e-6 * max(1.0, total):
        raise ValueError(
            f"Abnormal initial conditions: compartments sum to {summed}, but N={total}"
        )
    return total


def check_time(days, dt):
    """Check the simulation length and step size.

    Returns:
        (days as int, dt as float)

    Raises:
        ValueError: when days is not a positive integer or dt is not in (0, days].
    """
    days_value = check_numeric("Simulation length days", days)
    if days_value <= 0 or days_value != int(days_value):
        raise ValueError(
            f"Incorrect time parameter: days must be a positive integer, got {days_value}"
        )
    dt_value = check_numeric("Time step dt", dt)
    if dt_value <= 0 or dt_value > days_value:
        raise ValueError(
            f"Incorrect time parameter: dt must satisfy 0 < dt <= days, got dt={dt_value}"
        )
    return int(days_value), dt_value
