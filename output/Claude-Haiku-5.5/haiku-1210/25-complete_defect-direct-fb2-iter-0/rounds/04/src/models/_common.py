"""Shared configuration and parameter validation helpers for the models."""

import math


def merge_config(defaults, config):
    """Merge a user configuration over default values.

    Raises ValueError when config is neither None nor a dictionary.
    """
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def _to_float(name, value):
    """Convert a value to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a real number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name, value):
    """Return value as float; raise ValueError if negative or invalid."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name, value):
    """Return value as float; raise ValueError if not strictly positive."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_days(days):
    """Return the simulation length as a positive integer number of days."""
    number = _to_float("days", days)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def check_population(N, **counts):
    """Check that the initial compartment counts sum to the total population N."""
    for name, value in counts.items():
        if value < 0:
            raise ValueError(f"initial count {name} must be non-negative")
    total = sum(counts.values())
    tolerance = 1e-6 * max(float(N), 1.0)
    if abs(total - N) > tolerance:
        parts = ", ".join(f"{k}={v}" for k, v in counts.items())
        raise ValueError(f"initial counts ({parts}) sum to {total}, expected N={N}")
