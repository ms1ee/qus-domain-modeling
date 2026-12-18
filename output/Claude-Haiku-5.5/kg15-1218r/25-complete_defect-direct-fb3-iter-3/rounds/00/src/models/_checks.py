"""Validation helpers shared by the compartmental and spatial models."""

import math
from collections.abc import Mapping


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the entries of ``config``.

    Raises ValueError when ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping of parameter names to values")
    merged.update(config)
    return merged


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Return ``value`` as float, requiring it to be >= 0."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name, value):
    """Return ``value`` as float, requiring it to be > 0."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_days(value):
    """Return the simulation length as a positive integer."""
    number = to_float("days", value)
    if number < 1 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {value!r}")
    return int(number)


def check_dt(value):
    """Return the time step; it must be positive, at most 1 day and divide a day."""
    dt = check_positive("dt", value)
    if dt > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value!r}")
    steps = 1.0 / dt
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(f"1/dt must be an integer number of steps per day, got {value!r}")
    return dt


def check_population_split(total, compartments):
    """Check that the initial compartments are non-negative and sum to ``total``."""
    total = check_positive("N", total)
    running = 0.0
    for name, value in compartments.items():
        running += check_nonnegative(name, value)
    if abs(running - total) > 1e-6 * max(1.0, total):
        raise ValueError(
            f"initial compartments must sum to N={total:g}, got {running:g}"
        )
    return total
