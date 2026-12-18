"""Shared numerical helpers for the compartmental models."""

import math

import numpy as np


def validate_days(days):
    """Return days as a positive int; raise ValueError otherwise."""
    try:
        value = int(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days must be a positive integer, got {days!r}") from exc
    if value != days or value <= 0:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return value


def validate_non_negative(name, value):
    """Return value as float; raise ValueError if not finite or negative."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be finite and non-negative, got {value!r}")
    return number


def validate_positive(name, value):
    """Return value as float; raise ValueError if not finite or not positive."""
    number = validate_non_negative(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def _validate_dt(dt):
    """Raise ValueError unless dt is a finite number in (0, 1]."""
    if isinstance(dt, bool) or not isinstance(dt, (int, float, np.integer, np.floating)):
        raise ValueError(f"dt must be a number in (0, 1], got {dt!r}")
    if not math.isfinite(float(dt)) or dt <= 0 or dt > 1:
        raise ValueError(f"dt must be a number in (0, 1], got {dt!r}")
    return float(dt)


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for time step dt.

    Used for the number of recording steps; dt must lie in (0, 1].
    """
    value = _validate_dt(dt)
    return max(1, int(math.ceil(1.0 / value - 1e-12)))


def day_step_sizes(dt):
    """Return the list of step lengths (in days) that make up one day.

    Each full step has length dt; a shorter final step is added when dt does
    not divide one day evenly, so the step lengths always sum to exactly 1.
    """
    value = _validate_dt(dt)
    full = int(math.floor(1.0 / value + 1e-12))
    sizes = [value] * full
    remainder = 1.0 - full * value
    if remainder > 1e-12:
        sizes.append(remainder)
    if not sizes:
        sizes = [1.0]
    return sizes


def validate_population(total_population, compartments):
    """Raise ValueError unless the compartment values sum to the population."""
    total = float(sum(compartments.values()))
    tolerance = 1e-6 * max(1.0, float(total_population))
    if abs(total - float(total_population)) > tolerance:
        raise ValueError(
            f"initial compartments sum to {total}, but population N={total_population}"
        )


def integrate_rk4(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(y) with classical RK4 and record daily values.

    Each day is split into steps of length dt (see day_step_sizes).
    Returns an array of shape (days + 1, n_states); row k is the state at day k.
    Negative values produced by numerical error are clipped to zero.
    """
    step_sizes = day_step_sizes(dt)
    n_days = validate_days(days)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for h in step_sizes:
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise RuntimeError("numerical instability: non-finite values in simulation")
    return out
