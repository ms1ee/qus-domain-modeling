"""Parameter validity, population conservation and time-grid checks."""

import math

import numpy as np


def check_finite_number(name, value):
    """Convert ``value`` to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Return ``value`` as float after checking it is >= 0."""
    number = check_finite_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    return number


def check_positive(name, value):
    """Return ``value`` as float after checking it is > 0."""
    number = check_finite_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be > 0, got {number}")
    return number


def check_time_params(days, dt):
    """Validate the simulation horizon and step size.

    Args:
        days: Number of simulated days (positive integer).
        dt: Step length in days; must divide one day (1, 0.5, 0.1, ...).

    Returns:
        tuple: (number of days as int, number of steps per day as int).
    """
    days_value = check_positive("days", days)
    if abs(days_value - round(days_value)) > 1e-9:
        raise ValueError(f"days must be an integer number of days, got {days}")
    dt_value = check_positive("dt", dt)
    if dt_value > 1.0:
        raise ValueError(f"dt must not exceed one day, got {dt}")
    steps = 1.0 / dt_value
    steps_int = int(round(steps))
    if abs(steps - steps_int) > 1e-9:
        raise ValueError(f"1/dt must be an integer (dt must divide a day), got dt={dt}")
    return int(round(days_value)), steps_int


def check_population(total, compartments):
    """Check that all compartments are non-negative and sum to ``total``.

    Args:
        total: Total population N.
        compartments: Mapping from compartment name to initial count.

    Returns:
        float: The validated total population.

    Raises:
        ValueError: If any compartment is negative or the sum differs from N.
    """
    total_value = check_positive("N", total)
    running = 0.0
    for name, value in compartments.items():
        running += check_nonnegative(name, value)
    if abs(running - total_value) > 1e-6 * max(1.0, total_value):
        raise ValueError(
            f"compartments sum to {running}, expected N={total_value}"
        )
    return total_value


def merge_config(defaults, overrides=None):
    """Return a new dict with ``overrides`` applied over ``defaults``."""
    merged = dict(defaults)
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ValueError("configuration must be a dict or None")
        merged.update(overrides)
    return merged


def check_conservation(total, population, rel_tol=1e-6):
    """Return True if every value of ``total`` equals ``population`` within tolerance."""
    values = np.asarray(total, dtype=float)
    return bool(np.all(np.abs(values - population) <= rel_tol * population))


def check_finite_array(name, array):
    """Convert to a float array and reject NaN/inf entries."""
    values = np.asarray(array, dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError(f"{name} contains non-finite values")
    return values
