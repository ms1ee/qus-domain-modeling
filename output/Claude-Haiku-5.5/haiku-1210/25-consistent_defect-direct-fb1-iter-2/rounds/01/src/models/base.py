"""Shared helpers for the epidemic models: parameter validation and numerical integration."""

import math
import numbers

import numpy as np


def merge_config(defaults, config):
    """Return a new dictionary with ``defaults`` overridden by ``config``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def as_float(name, value):
    """Convert ``value`` to a finite float, raising ValueError otherwise."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"Invalid parameter '{name}': expected a real number, got {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Invalid parameter '{name}': value must be finite, got {result}")
    return result


def check_nonnegative(name, value):
    """Validate that a parameter is a finite number >= 0."""
    result = as_float(name, value)
    if result < 0:
        raise ValueError(f"Negative value for '{name}' is not allowed: {result:g} is negative "
                         f"(negative values are invalid; must be >= 0)")
    return result


def check_rate(name, value, upper=None):
    """Validate a non-negative rate, optionally with an upper bound."""
    result = check_nonnegative(name, value)
    if upper is not None and result > upper:
        raise ValueError(f"Out-of-range parameter '{name}': {result:g} exceeds upper bound {upper:g}")
    return result


def check_population(value):
    """Validate the total population N (must be a positive number)."""
    population = as_float("N", value)
    if population <= 0:
        raise ValueError(f"Abnormal population value: N must be positive, got {population:g}")
    return population


def check_time_parameters(days, dt):
    """Validate the simulation length (positive integer days) and the time step in (0, 1]."""
    if (isinstance(days, bool) or not isinstance(days, numbers.Real)
            or not float(days).is_integer() or days <= 0):
        raise ValueError(f"Incorrect time parameter: 'days' must be a positive integer, got {days!r}")
    dt_value = as_float("dt", dt)
    if not 0.0 < dt_value <= 1.0:
        raise ValueError(f"Incorrect time parameter: 'dt' must lie in (0, 1], got {dt_value:g}")
    return int(days), dt_value


def check_initial_conditions(N, states):
    """Validate initial compartment counts: non-negative and summing to N.

    ``states`` maps compartment names (e.g. "S0") to counts. Returns a dict of floats.
    """
    values = {}
    for name, raw in states.items():
        value = as_float(name, raw)
        if value < 0:
            raise ValueError(f"Abnormal initial conditions: '{name}' = {value:g} must be non-negative")
        values[name] = value
    total = sum(values.values())
    if abs(total - N) > 1e-6 * max(1.0, N):
        parts = " + ".join(values)
        raise ValueError(f"Abnormal initial conditions: {parts} = {total:g} must equal N = {N:g}")
    return values


def steps_per_day(dt):
    """Number of integration sub-steps per day for a requested time step ``dt``."""
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` with classical RK4 and return daily samples.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    Negative values produced by numerical error are clipped to zero.
    """
    substeps = steps_per_day(dt)
    h = 1.0 / substeps
    y = np.asarray(y0, dtype=float)
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
