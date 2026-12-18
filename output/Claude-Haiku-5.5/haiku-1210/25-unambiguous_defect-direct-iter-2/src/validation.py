"""Parameter, configuration and result validation helpers."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_nonnegative(name, value):
    """Return ``value`` as float if it is >= 0, otherwise raise ValueError."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as float if it is > 0, otherwise raise ValueError."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_probability(name, value):
    """Return ``value`` as float if it lies in [0, 1]."""
    number = to_float(name, value)
    if number < 0 or number > 1:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def require_int(name, value, minimum=0):
    """Return ``value`` as int if it is an integer >= ``minimum``."""
    number = to_float(name, value)
    if number != int(number) or number < minimum:
        raise ValueError(
            f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def require_days(value):
    """Validate a simulation length in whole days (>= 1)."""
    return require_int("days", value, minimum=1)


def require_dt(value):
    """Validate a time step in days: 0 < dt <= 1."""
    number = require_positive("dt", value)
    if number > 1:
        raise ValueError(f"dt must not exceed 1 day, got {value!r}")
    return number


def require_population_balance(total, compartments, tol=1e-6):
    """Check that the initial compartments add up to the total population."""
    current = sum(compartments.values())
    if abs(current - total) > tol * max(1.0, total):
        raise ValueError(
            f"initial compartments sum to {current}, expected N={total}")


def population_is_conserved(compartments, total, rel_tol=1e-6):
    """Result consistency check: every time point sums to ``total``.

    ``compartments`` maps compartment names to numpy arrays of equal length.
    Returns False if the arrays are not finite or the sums deviate.
    """
    stacked = np.vstack([np.asarray(v, dtype=float)
                         for v in compartments.values()])
    if not np.all(np.isfinite(stacked)):
        return False
    totals = stacked.sum(axis=0)
    return bool(np.max(np.abs(totals - total)) <= rel_tol * max(total, 1.0))
