"""Input validation helpers shared by the models and the data pipeline."""

import math


def check_finite(name, value):
    """Return ``value`` as a float, raising ValueError if it is not a finite number."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name, value):
    """Return ``value`` as a float that is >= 0."""
    number = check_finite(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_positive(name, value):
    """Return ``value`` as a float that is > 0."""
    number = check_finite(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_probability(name, value):
    """Return ``value`` as a float in the closed interval [0, 1]."""
    number = check_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def check_days(days):
    """Return the simulation length as a positive integer number of days."""
    number = check_finite("days", days)
    if number < 1.0 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(number)


def check_dt(dt):
    """Return the time step, which must satisfy 0 < dt <= 1 (in days)."""
    number = check_finite("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt}")
    return number


def check_count(name, value, minimum=0):
    """Return ``value`` as an integer that is at least ``minimum``."""
    number = check_finite(name, value)
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value}")
    return int(number)


def check_population(total_population, compartments):
    """Validate compartment sizes against the total population.

    Args:
        total_population: total population N (positive).
        compartments: mapping of compartment name -> initial count.

    Returns:
        dict of validated float values.

    Raises:
        ValueError: if any compartment is negative or the sum exceeds N.
    """
    total_population = check_positive("N", total_population)
    checked = {}
    for name, value in compartments.items():
        checked[name] = check_non_negative(name, value)
    total = sum(checked.values())
    if total > total_population * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {total}, which exceeds N={total_population}"
        )
    return checked
