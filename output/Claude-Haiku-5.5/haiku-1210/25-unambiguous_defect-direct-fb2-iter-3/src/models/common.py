"""Shared helpers: parameter validation and fixed-step Runge-Kutta integration."""

import math

import numpy as np


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Validate that a parameter is a finite, non-negative number."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name, value):
    """Validate that a parameter is a finite, strictly positive number."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_probability(name, value):
    """Validate that a parameter lies in [0, 1]."""
    number = check_nonnegative(name, value)
    if number > 1:
        raise ValueError(f"{name} must not exceed 1, got {value!r}")
    return number


def check_days(days):
    """Validate the simulation length: a positive integer number of days."""
    number = to_float("days", days)
    if number < 1 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def check_dt(dt):
    """Validate the time step (in days): 0 < dt <= 1."""
    number = check_positive("dt", dt)
    if number > 1:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return number


def check_population_split(total, parts):
    """Ensure the initial compartments add up to the total population."""
    partsum = float(sum(parts.values()))
    if abs(partsum - total) > 1e-6 * max(total, 1.0):
        detail = ", ".join(f"{k}={v:g}" for k, v in parts.items())
        raise ValueError(
            f"initial compartments sum to {partsum:g}, expected N={total:g} ({detail})"
        )


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with classical RK4 and sample once per day.

    Args:
        rhs: callable returning a numpy array of derivatives.
        y0: initial state vector.
        days: number of simulated days.
        dt: step size in days (rounded to 1/k for an integer k).

    Returns:
        numpy array of shape (days + 1, len(y0)) with the state at days 0..days.
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartments are counts; clip tiny negative numerical noise.
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise RuntimeError("numerical instability: non-finite values in simulation")
    return out
