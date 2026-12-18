"""Shared parameter validation helpers for the epidemic models.

Every helper raises ``ValueError`` with a message that names the offending
parameter, states that the value is invalid, and gives the reason. Messages
use plain, lowercase keywords (negative, out of range, invalid, abnormal,
population, time parameter, initial conditions) so that the anomaly type is
clear to callers.
"""

import math
import numbers
from collections.abc import Mapping


def as_config_dict(config):
    """Return a plain dict copy of a configuration (``None`` means no overrides)."""
    if config is None:
        return {}
    if not isinstance(config, Mapping):
        raise ValueError(
            f"Invalid configuration: expected a dict, got {type(config).__name__}."
        )
    return dict(config)


def default_susceptible(total, *others):
    """Return ``total - sum(others)`` or ``None`` if the inputs are not numeric."""
    try:
        return float(total) - sum(float(value) for value in others)
    except (TypeError, ValueError):
        return None


def require_number(name, value):
    """Ensure ``value`` is a finite real number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(
            f"Invalid parameter '{name}': expected a real number, got {value!r}."
        )
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(
            f"Invalid parameter '{name}': value {number} is not finite (invalid value)."
        )
    return number


def require_non_negative(name, value):
    """Ensure a parameter is a finite number >= 0."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(
            f"Negative value for parameter '{name}': {number} is negative and invalid "
            f"(must be non-negative, >= 0)."
        )
    return number


def require_positive(name, value):
    """Ensure a parameter is a finite number > 0."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(
            f"Invalid value for parameter '{name}': {number} (must be positive, > 0)."
        )
    return number


def require_in_range(name, value, low, high):
    """Ensure a parameter lies within the closed interval [low, high]."""
    number = require_number(name, value)
    if not low <= number <= high:
        raise ValueError(
            f"Out-of-range parameter '{name}': {number} is out of range [{low}, {high}] "
            f"and invalid."
        )
    return number


def require_rate(name, value, upper=10.0):
    """Ensure a rate parameter is non-negative and below a plausible upper bound."""
    number = require_non_negative(name, value)
    return require_in_range(name, number, 0.0, upper)


def require_population(value):
    """Ensure the total population N is a sensible positive number."""
    number = require_number("N", value)
    if number < 1:
        raise ValueError(
            f"Abnormal population value: N={number} is invalid "
            f"(population must be a positive number, at least 1)."
        )
    return number


def require_time(days, dt):
    """Validate the simulation length (positive integer days) and step size (0 < dt <= 1)."""
    if isinstance(days, bool) or not isinstance(days, numbers.Real):
        raise ValueError(
            f"Incorrect time parameter: days={days!r} is invalid "
            f"(days must be a positive integer)."
        )
    days_value = float(days)
    if not math.isfinite(days_value) or not days_value.is_integer() or days_value <= 0:
        raise ValueError(
            f"Incorrect time parameter: days={days} is invalid "
            f"(days must be a positive integer)."
        )
    dt_value = require_number("dt", dt)
    if not 0.0 < dt_value <= 1.0:
        raise ValueError(
            f"Incorrect time parameter: dt={dt_value} is invalid "
            f"(time step must satisfy 0 < dt <= 1 day)."
        )
    return int(days_value), dt_value


def require_initial_conditions(total, **components):
    """Check non-negative initial compartments that must sum to the population ``total``."""
    total_value = require_number("N", total)
    running = 0.0
    for name, value in components.items():
        number = require_number(name, value)
        if number < 0:
            raise ValueError(
                f"Abnormal initial condition: {name}={number} is negative and invalid."
            )
        running += number
    if abs(running - total_value) > 1e-6 * max(1.0, total_value):
        detail = ", ".join(f"{key}={float(val)}" for key, val in components.items())
        raise ValueError(
            f"Abnormal initial conditions: {detail} sum to {running}, but the total "
            f"population N={total_value}; the initial conditions are invalid."
        )
