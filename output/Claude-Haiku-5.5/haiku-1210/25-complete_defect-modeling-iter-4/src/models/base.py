"""Shared numerical integrator and validation helpers for the epidemic models."""

import math
import numbers

import numpy as np


def require_positive(name, value):
    """Return ``value`` as float after checking it is a finite number greater than zero."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return float(value)


def require_non_negative(name, value):
    """Return ``value`` as float after checking it is a finite number >= 0."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return float(value)


def require_positive_int(name, value):
    """Return ``value`` as int after checking it is an integer greater than zero."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(value)


def merge_config(defaults, config):
    """Merge a user configuration (or None) over a dictionary of defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_time_grid(days, dt):
    """Validate the simulation length and step.

    Returns (days, steps_per_day). The step ``dt`` must divide one day exactly so that
    daily values can be sampled from the integrator.
    """
    days = require_positive_int("days", days)
    dt = require_positive("dt", dt)
    if dt > 1.0:
        raise ValueError("dt must not exceed one day")
    steps = round(1.0 / dt)
    if abs(1.0 / dt - steps) > 1e-9:
        raise ValueError("1/dt must be an integer so that daily values can be sampled")
    return days, int(steps)


def require_population_balance(total, compartments):
    """Check that the initial compartments are non-negative and sum to the population."""
    values = {key: require_non_negative(key, val) for key, val in compartments.items()}
    current = sum(values.values())
    if abs(current - total) > 1e-6 * total:
        raise ValueError(
            f"initial compartments sum to {current}, but the population N={total}"
        )
    return values


def integrate_rk4(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with the classical Runge-Kutta (RK4) scheme.

    Returns an array of shape (days + 1, n) with the state at each integer day.
    Compartments are clipped at zero to avoid small negative numerical values.
    """
    days, steps_per_day = check_time_grid(days, dt)
    h = 1.0 / steps_per_day
    state = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(state)
            k2 = rhs(state + 0.5 * h * k1)
            k3 = rhs(state + 0.5 * h * k2)
            k4 = rhs(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        trajectory[day] = state
    if not np.all(np.isfinite(trajectory)):
        raise RuntimeError("numerical integration produced non-finite values")
    return trajectory
