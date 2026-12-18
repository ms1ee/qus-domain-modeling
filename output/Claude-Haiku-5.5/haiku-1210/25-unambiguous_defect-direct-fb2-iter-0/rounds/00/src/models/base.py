"""Shared validation helpers and the fixed-step RK4 integrator."""

import math

import numpy as np


def to_float(name, value):
    """Convert a value to a finite float or raise ValueError."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return result


def require_nonnegative(name, value):
    """Return value as float, raising ValueError if it is negative."""
    result = to_float(name, value)
    if result < 0:
        raise ValueError(f"{name} must be non-negative, got {result}")
    return result


def require_positive(name, value):
    """Return value as float, raising ValueError if it is not positive."""
    result = to_float(name, value)
    if result <= 0:
        raise ValueError(f"{name} must be positive, got {result}")
    return result


def require_time_settings(days, dt):
    """Validate the simulation length (days) and step size (dt)."""
    day_count = to_float("days", days)
    if day_count <= 0 or day_count != int(day_count):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    step = to_float("dt", dt)
    if not 0 < step <= 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt!r}")
    return int(day_count), step


def steps_per_day(dt):
    """Number of integrator sub-steps per simulated day."""
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(derivative, y0, days, dt):
    """Integrate dy/dt = derivative(t, y) with fixed-step RK4.

    The step size is 1/round(1/dt) days. The returned array has shape
    (days + 1, n_states) and holds the state at the end of each day,
    starting with the initial state at day 0.

    Raises RuntimeError if the solution becomes non-finite.
    """
    days = int(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(days):
        for _ in range(n_sub):
            k1 = derivative(t, y)
            k2 = derivative(t + h / 2.0, y + h / 2.0 * k1)
            k3 = derivative(t + h / 2.0, y + h / 2.0 * k2)
            k4 = derivative(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        if not np.all(np.isfinite(y)):
            raise RuntimeError("numerical instability: non-finite state")
        out[day + 1] = y
    return out
