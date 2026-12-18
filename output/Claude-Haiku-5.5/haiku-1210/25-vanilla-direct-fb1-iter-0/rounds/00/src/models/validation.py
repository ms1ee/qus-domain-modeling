"""Parameter validation helpers shared by all models.

Every helper raises ``ValueError`` with a specific, human-readable message.
"""
from __future__ import annotations

import math
import numbers
from typing import Mapping

MAX_RATE = 100.0
MAX_POPULATION = 1e10


def require_number(name, value, minimum=None, maximum=None, strict=False):
    """Check that ``value`` is a finite real number inside the given range.

    Args:
        name: Parameter name used in error messages.
        value: Value to check.
        minimum: Lower bound (inclusive unless ``strict``).
        maximum: Upper bound (inclusive).
        strict: If True the lower bound is exclusive.

    Returns:
        The value converted to float.
    """
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {number}")
    if minimum is not None and (number < minimum or (strict and number == minimum)):
        if strict:
            message = f"{name} must be greater than {minimum} (got {number})"
        elif minimum == 0:
            message = f"{name} must not be negative (got {number})"
        else:
            message = f"{name} must be at least {minimum} (got {number})"
        raise ValueError(message)
    if maximum is not None and number > maximum:
        raise ValueError(
            f"{name} is out of range: {number} exceeds the upper limit {maximum}"
        )
    return number


def require_int(name, value, minimum=0, maximum=None):
    """Check that ``value`` is an integer inside the given range."""
    number = require_number(name, value, minimum=minimum, maximum=maximum)
    if number != int(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def check_population(population):
    """Validate the total population N (must be a positive number)."""
    return require_number(
        "population N", population, minimum=0, strict=True, maximum=MAX_POPULATION
    )


def check_rate(name, value, maximum=MAX_RATE):
    """Validate a non-negative per-day rate with an upper sanity limit."""
    return require_number(name, value, minimum=0.0, maximum=maximum)


def check_time(days, dt):
    """Validate the simulation length (positive integer days) and time step.

    Returns:
        Tuple ``(days, dt)`` with ``days`` as int and ``dt`` as float.
    """
    if (
        isinstance(days, bool)
        or not isinstance(days, numbers.Real)
        or not math.isfinite(float(days))
        or float(days) != int(days)
        or int(days) < 1
    ):
        raise ValueError(f"time parameter days must be a positive integer, got {days!r}")
    dt = require_number("time step dt", dt, minimum=0, strict=True, maximum=1.0)
    return int(days), dt


def check_initial_conditions(population, values: Mapping[str, object], require_total=False):
    """Validate initial compartment counts.

    Args:
        population: Total population N.
        values: Mapping of compartment name to initial count.
        require_total: If True the counts must sum to N; otherwise they must
            not exceed N.

    Returns:
        Dict of compartment name to float value.
    """
    checked = {
        name: require_number(name, value, minimum=0.0, maximum=population)
        for name, value in values.items()
    }
    total = sum(checked.values())
    tolerance = 1e-6 * max(population, 1.0)
    names = " + ".join(checked.keys())
    if require_total:
        if abs(total - population) > tolerance:
            raise ValueError(
                f"inconsistent initial conditions: {names} = {total:g} "
                f"but population N = {population:g}"
            )
    elif total > population + tolerance:
        raise ValueError(
            f"initial conditions exceed the population: {names} = {total:g} "
            f"> N = {population:g}"
        )
    return checked
