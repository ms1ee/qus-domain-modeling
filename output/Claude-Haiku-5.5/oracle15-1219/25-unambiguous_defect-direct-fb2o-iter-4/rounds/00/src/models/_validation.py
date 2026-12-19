"""Shared parameter validation helpers used by all epidemic models."""

import math


def merge_config(defaults, config):
    """Return a new dict with ``defaults`` overridden by ``config`` values."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged.update(config)
    return merged


def require_number(name, value):
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float, raising ``ValueError`` if it is negative."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, raising ``ValueError`` if not strictly positive."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_probability(name, value):
    """Return ``value`` as float, raising ``ValueError`` if outside [0, 1]."""
    number = require_number(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {number}")
    return number


def require_days(name, value):
    """Return ``value`` as a positive int, raising ``ValueError`` otherwise."""
    number = require_number(name, value)
    if number < 1 or number != int(number):
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def check_initial_total(total, population, label="initial compartments"):
    """Ensure the initial compartment sum does not exceed the population."""
    if total > population * (1.0 + 1e-9):
        raise ValueError(
            f"{label} sum to {total:g}, which exceeds the population N={population:g}"
        )
