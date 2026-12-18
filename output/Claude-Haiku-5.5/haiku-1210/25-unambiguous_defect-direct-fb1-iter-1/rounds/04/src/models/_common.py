"""Shared helpers: parameter validation and fixed-step RK4 integration."""

import math

import numpy as np


def require_number(name, value, minimum=None, allow_equal=True):
    """Convert value to a finite float and check its lower bound.

    Raises ValueError with a descriptive message on any violation.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        violated = number < minimum or (number == minimum and not allow_equal)
        if violated:
            op = ">=" if allow_equal else ">"
            raise ValueError(f"{name} must be {op} {minimum}, got {value!r}")
    return number


def require_days(days):
    """Validate the simulation length (a positive integer number of days)."""
    number = require_number("days", days, minimum=1)
    if number != int(number):
        raise ValueError(f"days must be an integer, got {days!r}")
    return int(number)


def require_time_step(dt):
    """Validate the time step dt (positive, finite)."""
    return require_number("dt", dt, minimum=0, allow_equal=False)


def steps_per_day(dt):
    """Number of integration sub-steps per simulated day.

    Time steps larger than one day are clamped to one step per day.
    """
    dt = require_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def require_population(total, compartments):
    """Check that the initial compartments are non-negative and sum to N."""
    total = require_number("N", total, minimum=0, allow_equal=False)
    values = {name: require_number(name, value, minimum=0)
              for name, value in compartments.items()}
    summed = sum(values.values())
    if abs(summed - total) > 1e-6 * total:
        raise ValueError(
            f"initial compartments sum to {summed}, but N={total}")
    return total


def integrate_daily(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) with classical RK4 and record one row per day.

    Returns an array of shape (days + 1, n_states); row 0 is the initial state.
    Negative values produced by numerical error are clipped to zero.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
