"""Shared numerical helpers: config merging, validation and fixed-step RK4 integration."""

import math
import numbers

import numpy as np


def merge_config(defaults, config):
    """Return a new dict where values from ``config`` override ``defaults``.

    Raises ValueError if ``config`` is neither None nor a dict.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def is_finite_number(value):
    """Return True for finite real numbers (booleans are rejected)."""
    return (isinstance(value, numbers.Real)
            and not isinstance(value, bool)
            and math.isfinite(float(value)))


def validate_positive(name, value):
    """Check that ``value`` is a finite number > 0 and return it as float."""
    if not is_finite_number(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return float(value)


def validate_non_negative(name, value):
    """Check that ``value`` is a finite number >= 0 and return it as float."""
    if not is_finite_number(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return float(value)


def validate_time(days, dt):
    """Validate the simulation length and step size.

    days must be a positive integer; dt must lie in (0, 1] and 1/dt must be an
    integer so that one value per day can be sampled exactly.
    Returns (int(days), float(dt)).
    """
    if not is_finite_number(days) or float(days) != int(days) or int(days) <= 0:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    if not is_finite_number(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"dt must be in (0, 1], got {dt!r}")
    steps_per_day = 1.0 / dt
    if abs(steps_per_day - round(steps_per_day)) > 1e-9:
        raise ValueError(f"1/dt must be an integer, got dt={dt!r}")
    return int(days), float(dt)


def validate_population(total, compartments):
    """Check non-negative initial compartments whose sum equals the population."""
    total = validate_positive("N", total)
    for name, value in compartments.items():
        validate_non_negative(name, value)
    summed = float(sum(compartments.values()))
    if abs(summed - total) > 1e-6 * total:
        raise ValueError(f"initial compartments sum to {summed}, expected N={total}")
    return total


def rk4_integrate(derivative, y0, days, dt):
    """Integrate dy/dt = derivative(y) with classical RK4.

    Returns an array of shape (days + 1, n_states) sampled once per day,
    starting from the initial state at day 0.
    """
    days, dt = validate_time(days, dt)
    y = np.asarray(y0, dtype=float).copy()
    n_steps = int(round(days / dt))
    stride = int(round(1.0 / dt))
    output = np.empty((n_steps + 1, y.size), dtype=float)
    output[0] = y
    for step in range(n_steps):
        k1 = derivative(y)
        k2 = derivative(y + 0.5 * dt * k1)
        k3 = derivative(y + 0.5 * dt * k2)
        k4 = derivative(y + dt * k3)
        y = y + (dt / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        output[step + 1] = y
    if not np.all(np.isfinite(output)):
        raise RuntimeError("numerical integration produced non-finite values")
    return output[::stride]
