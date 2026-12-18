"""Shared numerical utilities for the deterministic epidemic models.

Provides a fixed-step fourth-order Runge-Kutta integrator that returns one
state vector per simulated day, plus argument validation helpers.
"""

import numpy as np


def is_real_number(value):
    """Return True when value is a finite real number (bool is rejected)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return bool(np.isfinite(value))


def validate_positive(name, value):
    """Raise ValueError unless value is a positive finite number."""
    if not is_real_number(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return float(value)


def validate_non_negative(name, value):
    """Raise ValueError unless value is a non-negative finite number."""
    if not is_real_number(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative finite number, got {value!r}")
    return float(value)


def validate_days(days):
    """Raise ValueError unless days is a positive integer; returns it as int."""
    if isinstance(days, bool) or not isinstance(days, (int, np.integer)) or days <= 0:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(days)


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for time step dt.

    The effective step is 1/round(1/dt) days, so that output falls exactly on
    integer days. Raises ValueError unless 0 < dt <= 1.
    """
    if not is_real_number(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt!r}")
    return int(round(1.0 / dt))


def check_population(total, population, label):
    """Raise ValueError when compartment totals do not add up to the population."""
    if abs(total - population) > 1e-6 * max(abs(population), 1.0):
        raise ValueError(f"{label} must equal the population N={population}, got {total}")


def merge_config(defaults, config):
    """Return a copy of defaults updated with config (None means defaults only)."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def rk4_daily(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with RK4 and return states at integer days.

    Parameters
    ----------
    rhs : callable mapping a state vector to its time derivative
    y0 : initial state vector (day 0)
    days : number of simulated days
    dt : integration step in days (0 < dt <= 1)

    Returns
    -------
    numpy array of shape (days + 1, len(y0)).
    """
    stride = steps_per_day(dt)
    days = validate_days(days)
    h = 1.0 / stride
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(stride):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartments are counts, so small negative round-off is clipped.
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise RuntimeError("numerical integration produced non-finite values")
    return out
