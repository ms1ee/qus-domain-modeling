"""Parameter and data validation helpers shared by all modules."""

import math


def as_finite_float(name, value):
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float if it is strictly positive."""
    number = as_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as float if it is zero or positive."""
    number = as_finite_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive_integer(name, value):
    """Return ``value`` as int if it is a positive integer."""
    number = require_positive(name, value)
    if abs(number - round(number)) > 1e-9:
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(round(number))


def require_nonnegative_integer(name, value):
    """Return ``value`` as int if it is a non-negative integer."""
    number = require_nonnegative(name, value)
    if abs(number - round(number)) > 1e-9:
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(round(number))


def require_sum_equal(total_name, total, parts, tol=1e-6):
    """Check that the initial compartments in ``parts`` sum to ``total``."""
    parts_sum = sum(float(v) for v in parts.values())
    total_value = float(total)
    if abs(parts_sum - total_value) > tol * max(1.0, abs(total_value)):
        raise ValueError(
            f"initial compartments {list(parts)} sum to {parts_sum}, "
            f"which does not match {total_name}={total}")
