"""Shared helpers: parameter validation and a fixed-step fourth-order Runge-Kutta integrator."""

import math

import numpy as np


def require_finite(name, value):
    """Convert value to float and make sure it is a finite number."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return value as float, raising ValueError when it is negative."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name, value):
    """Return value as float, raising ValueError when it is not strictly positive."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_integer(name, value, minimum=0):
    """Return value as int, raising ValueError unless it is an integer >= minimum."""
    number = require_finite(name, value)
    if number != int(number) or int(number) < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def resolve_time_step(dt):
    """Return (effective_step, steps_per_day) for a requested step length dt in days.

    The step is rounded so that an integer number of steps covers exactly one day,
    which keeps daily output aligned with integer days.
    """
    dt = require_positive("dt", dt)
    if dt > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    stride = int(round(1.0 / dt))
    return 1.0 / stride, stride


def integrate_rk4(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) over [0, days] and sample the state once per day.

    Args:
        rhs: callable taking a numpy state vector and returning its derivative.
        y0: initial state vector.
        days: number of simulated days (>= 1).
        dt: integration step in days (0 < dt <= 1).

    Returns:
        numpy array of shape (days + 1, len(y0)); row k is the state on day k.
    """
    step, stride = resolve_time_step(dt)
    days = require_integer("days", days, minimum=1)
    y = np.asarray(y0, dtype=float).copy()
    if np.any(y < 0):
        raise ValueError("initial state must not contain negative values")
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(stride):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * step * k1)
            k3 = rhs(y + 0.5 * step * k2)
            k4 = rhs(y + step * k3)
            y = y + (step / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        # Compartment sizes cannot be negative; clip tiny numerical undershoots.
        y = np.maximum(y, 0.0)
        out[day] = y
    return out
