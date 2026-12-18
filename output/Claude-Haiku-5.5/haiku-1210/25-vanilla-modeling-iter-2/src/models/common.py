"""Shared helpers: configuration merging, value validation and the RK4 day integrator."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return defaults updated by ``config`` (None means use defaults only)."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def to_float(name, value, minimum=None, maximum=None):
    """Convert ``value`` to a finite float, checking optional bounds."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a real number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value!r}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {value!r}")
    return number


def to_int(name, value, minimum=None):
    """Convert ``value`` to an integer, rejecting non-integral numbers."""
    number = to_float(name, value, minimum=minimum)
    if number != math.floor(number):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(number)


def validate_time(days, dt):
    """Validate the simulation length (days >= 1) and the time step (0 < dt <= 1)."""
    days_int = to_int("days", days, minimum=1)
    dt_float = to_float("dt", dt)
    if not (0.0 < dt_float <= 1.0):
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt!r}")
    return days_int, dt_float


def steps_per_day(dt):
    """Number of integrator sub-steps needed per simulated day."""
    return max(1, int(round(1.0 / dt)))


def integrate_daily(derivative, y0, days, dt=1.0):
    """Integrate dy/dt = derivative(y) with classic RK4 and record one state per day.

    Returns an array of shape (days + 1, n) where row ``d`` is the state at day ``d``.
    Negative values produced by numerical error are clipped to zero.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
