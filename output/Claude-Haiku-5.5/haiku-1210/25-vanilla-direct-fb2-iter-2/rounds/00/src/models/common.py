"""Shared helpers: configuration merging, parameter validation and numerical integration."""
import math
import numbers

import numpy as np


def merge_config(defaults, config):
    """Return a copy of defaults updated with the user-supplied config values."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def is_finite_number(value):
    """True if value is a real, non-boolean, finite number."""
    return (isinstance(value, numbers.Real) and not isinstance(value, bool)
            and math.isfinite(value))


def check_time_parameters(days, dt):
    """Validate the simulation length and step size.

    Returns (days as int, number of integration steps per day).
    Raises ValueError on incorrect time parameters.
    """
    if not is_finite_number(days) or days <= 0 or int(days) != days:
        raise ValueError(
            f"Incorrect time parameter: days must be a positive integer, got {days!r}")
    if not is_finite_number(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"Incorrect time parameter: dt must be in (0, 1], got {dt!r}")
    steps = 1.0 / dt
    if abs(steps - round(steps)) > 1e-9:
        raise ValueError(
            f"Incorrect time parameter: 1/dt must be an integer number of steps, got dt={dt}")
    return int(days), int(round(steps))


def check_population(N):
    """Validate the total population N and return it as float."""
    if not is_finite_number(N) or N <= 0:
        raise ValueError(
            f"Abnormal population value: N must be a positive finite number, got {N!r}")
    return float(N)


def check_nonnegative(name, value):
    """Validate a non-negative finite value and return it as float."""
    if not is_finite_number(value) or value < 0:
        raise ValueError(
            f"Negative or invalid value: {name} must be a non-negative finite number, "
            f"got {value!r}")
    return float(value)


def check_nonnegative_keys(config, keys, label="parameter"):
    """Collect issue messages for keys that are not non-negative finite numbers."""
    issues = []
    for key in keys:
        value = config.get(key)
        if not is_finite_number(value):
            issues.append(f"invalid {label}: {key} must be a finite number, got {value!r}")
        elif value < 0:
            issues.append(f"negative {label}: {key}={value} must be >= 0")
    return issues


def initial_sum_issue(N, values):
    """Return a message if the compartment values do not add up to N, else None."""
    total = float(sum(values.values()))
    if abs(total - N) > 1e-6 * max(abs(N), 1.0):
        parts = " + ".join(values.keys())
        return (f"abnormal initial conditions: {parts} = {total:g} must equal "
                f"N = {N:g}")
    return None


def integrate_rk4(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(y) with classical RK4.

    Records the state at the start of each day. States are clipped at zero.
    Returns an array of shape (days + 1, n_states).
    """
    _, steps_per_day = check_time_parameters(days, dt)
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
