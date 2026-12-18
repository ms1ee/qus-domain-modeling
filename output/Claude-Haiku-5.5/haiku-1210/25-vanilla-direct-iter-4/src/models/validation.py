"""Shared parameter validation helpers for all epidemic models.

Every helper raises ``ValueError`` with a specific, human-readable message so
that the calling program can report the problem instead of crashing.
"""
import math
import numbers

MAX_RATE_PER_DAY = 100.0
_REL_TOL = 1e-9


def as_finite_float(name, value):
    """Return ``value`` as float, rejecting non-numeric, NaN and infinite input."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"{name} must be a finite number, got {number}")
    return number


def check_non_negative(name, value):
    """Reject negative values (e.g. a negative transmission rate)."""
    number = as_finite_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def check_positive(name, value):
    """Reject zero and negative values."""
    number = as_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def check_range(name, value, lower, upper):
    """Reject values outside the closed interval [lower, upper]."""
    number = as_finite_float(name, value)
    if not lower <= number <= upper:
        raise ValueError(f"{name} = {number} is out of range [{lower}, {upper}]")
    return number


def check_rate(name, value):
    """Validate a per-day rate: non-negative and not absurdly large."""
    number = check_non_negative(name, value)
    if number > MAX_RATE_PER_DAY:
        raise ValueError(
            f"{name} = {number} is out of range [0, {MAX_RATE_PER_DAY}] per day"
        )
    return number


def check_population(population):
    """Validate the total population N (must be a positive finite number)."""
    return check_positive("population N", population)


def check_initial_conditions(population, **compartments):
    """Check that initial compartment counts are non-negative and sum to <= N."""
    total = 0.0
    for name, value in compartments.items():
        total += check_non_negative(f"initial count {name}", value)
    limit = population * (1 + _REL_TOL) + _REL_TOL
    if total > limit:
        raise ValueError(
            f"initial conditions sum to {total:.6g}, which exceeds the population "
            f"N = {population:.6g}"
        )
    return total


def check_time_parameters(days, dt):
    """Validate the simulation length and step size.

    Returns ``(days_int, steps_per_day)``. ``days`` must be a positive integer
    and ``dt`` must lie in (0, 1] with 1/dt an integer so that the output is
    sampled exactly once per day.
    """
    days_value = as_finite_float("time parameter days", days)
    if days_value <= 0 or abs(days_value - round(days_value)) > 1e-9:
        raise ValueError(f"time parameter days must be a positive integer, got {days}")
    dt_value = as_finite_float("time parameter dt", dt)
    if dt_value <= 0 or dt_value > 1:
        raise ValueError(f"time parameter dt must lie in (0, 1], got {dt}")
    steps = 1.0 / dt_value
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(f"time parameter dt must divide one day evenly (1/dt integer), got {dt}")
    return int(round(days_value)), int(round(steps))
