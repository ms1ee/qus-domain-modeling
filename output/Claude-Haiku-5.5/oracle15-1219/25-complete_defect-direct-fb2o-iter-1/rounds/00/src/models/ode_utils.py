"""Shared numerical helpers for the epidemic models.

This module provides configuration merging, parameter validation helpers and a
fixed-step fourth-order Runge-Kutta integrator that samples the solution once
per day.
"""

import numbers

import numpy as np


def merge_config(defaults, config):
    """Merge user configuration values into a dictionary of defaults.

    Parameters
    ----------
    defaults : dict
        Default parameter values. Keys whose default is numeric are checked.
    config : dict or None
        User supplied overrides. ``None`` means "use all defaults".

    Returns
    -------
    dict
        The merged configuration.

    Raises
    ------
    ValueError
        If ``config`` is not a dict, or a numeric value is not a finite number.
    """
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")

    merged = dict(defaults)
    merged.update(config)

    for key, value in merged.items():
        if key not in defaults:
            continue
        if value is None and defaults[key] is None:
            continue
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ValueError(
                f"config value '{key}' must be a real number, got {value!r}"
            )
        if not np.isfinite(value):
            raise ValueError(f"config value '{key}' must be finite, got {value!r}")
    return merged


def check_positive(name, value, allow_zero=False):
    """Raise ValueError if ``value`` is negative (or zero when not allowed)."""
    if value < 0 or (value == 0 and not allow_zero):
        bound = "non-negative" if allow_zero else "positive"
        raise ValueError(f"parameter '{name}' must be {bound}, got {value}")


def to_days(days):
    """Validate a simulation length and return it as an ``int``.

    Raises
    ------
    ValueError
        If ``days`` is not a positive whole number.
    """
    if (
        isinstance(days, bool)
        or not isinstance(days, numbers.Real)
        or not float(days).is_integer()
        or days < 1
    ):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(days)


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for step size ``dt``.

    ``dt`` must satisfy ``0 < dt <= 1``; the day is divided into
    ``round(1 / dt)`` equal sub-steps.
    """
    if isinstance(dt, bool) or not isinstance(dt, numbers.Real):
        raise ValueError(f"dt must be a real number, got {dt!r}")
    if not (0 < dt <= 1):
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs, y0, days, dt=1.0):
    """Integrate an autonomous ODE system and sample it once per day.

    Parameters
    ----------
    rhs : callable
        Function ``rhs(y) -> dy/dt`` returning a numpy array.
    y0 : array-like
        Initial state vector at day 0.
    days : int
        Number of simulated days.
    dt : float
        Integration step in days (``1/round(1/dt)`` is used).

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, len(y0))``; row ``d`` is the state at day d.
    """
    days = to_days(days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub

    y = np.array(y0, dtype=float)
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
