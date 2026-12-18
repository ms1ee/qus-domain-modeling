"""Shared numerical utilities: configuration merging, parameter validation and RK4 integration."""

import math

import numpy as np


def merge_config(defaults, config):
    """Return a new dict with ``defaults`` overridden by the entries of ``config``.

    ``config`` may be None, in which case the defaults are returned unchanged.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_positive_int(name, value):
    """Validate that ``value`` is a positive integer and return it as ``int``."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return int(value)


def check_number(name, value, minimum=None):
    """Validate that ``value`` is a finite real number (optionally >= minimum)."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {number}")
    return number


def check_time_step(dt):
    """Validate the integration step length (in days)."""
    step = check_number("dt", dt)
    if step <= 0:
        raise ValueError(f"dt must be positive, got {step}")
    return step


def integrate_rk4(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with a fixed-step fourth-order Runge-Kutta scheme.

    The state is sampled once per day. Each day is split into ``round(1/dt)``
    sub-steps (at least one). Negative values produced by numerical error are
    clipped to zero after every day, since all state variables are populations.

    Returns an array of shape (days + 1, n_states); row 0 is the initial state.
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
