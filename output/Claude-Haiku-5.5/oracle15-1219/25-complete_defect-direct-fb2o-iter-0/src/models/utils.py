"""Shared numerical helpers used by all compartmental models."""

import numpy as np


def require_non_negative(name, value):
    """Return value as float; raise ValueError if non-numeric, non-finite or negative."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Parameter '{name}' must be numeric, got {value!r}") from exc
    if not np.isfinite(number) or number < 0.0:
        raise ValueError(f"Parameter '{name}' must be finite and non-negative, got {value!r}")
    return number


def require_positive(name, value):
    """Return value as float; raise ValueError unless it is strictly positive."""
    number = require_non_negative(name, value)
    if number == 0.0:
        raise ValueError(f"Parameter '{name}' must be strictly positive, got {value!r}")
    return number


def check_initial_total(total, components):
    """Check initial compartments are non-negative and sum to the population total."""
    for name, value in components.items():
        if not np.isfinite(value) or value < 0.0:
            raise ValueError(f"Initial value '{name}' must be non-negative, got {value}")
    summed = float(sum(components.values()))
    if abs(summed - total) > 1e-6 * max(total, 1.0):
        raise ValueError(f"Initial compartments sum to {summed}, expected N={total}")


def resolve_time_grid(days, dt=1.0):
    """Validate the horizon and step; return (integer days, steps per day).

    The effective step is 1 / steps_per_day, so that outputs are sampled every day.
    """
    try:
        days_value = float(days)
        dt_value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days and dt must be numeric: {exc}") from exc
    if not np.isfinite(days_value) or days_value <= 0 or not days_value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days!r}")
    if not np.isfinite(dt_value) or dt_value <= 0.0 or dt_value > 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt!r}")
    steps_per_day = max(1, int(round(1.0 / dt_value)))
    return int(days_value), steps_per_day


def rk4_integrate(rhs, y0, days, steps_per_day):
    """Integrate dy/dt = rhs(t, y) with classical RK4; sample once per day.

    Returns an array of shape (days + 1, n_states). States are clipped at zero.
    """
    state = np.asarray(y0, dtype=float).copy()
    if not np.all(np.isfinite(state)):
        raise ValueError("initial state contains non-finite values")
    h = 1.0 / steps_per_day
    trajectory = np.empty((days + 1, state.size))
    trajectory[0] = state
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(t, state)
            k2 = rhs(t + h / 2.0, state + h / 2.0 * k1)
            k3 = rhs(t + h / 2.0, state + h / 2.0 * k2)
            k4 = rhs(t + h, state + h * k3)
            state = np.maximum(state + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
            t += h
        if not np.all(np.isfinite(state)):
            raise RuntimeError("numerical instability: non-finite state encountered")
        trajectory[day] = state
    return trajectory
