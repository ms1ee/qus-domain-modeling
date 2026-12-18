"""Shared numerical helpers and input validation for all models."""

import math

import numpy as np


def to_float(name, value):
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as float, raising ``ValueError`` if it is negative."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name, value):
    """Return ``value`` as float, raising ``ValueError`` if it is not positive."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_int(name, value, minimum=0):
    """Return ``value`` as int, raising ``ValueError`` if not an integer >= minimum."""
    number = to_float(name, value)
    if number != int(number) or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def validate_time_settings(days, dt):
    """Validate the simulation horizon ``days`` and step size ``dt`` (in days).

    Returns
    -------
    tuple
        ``(days, dt)`` with ``days`` as ``int`` and ``dt`` as ``float``.
    """
    try:
        days_int = int(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days must be a positive integer, got {days!r}") from exc
    if days_int != to_float("days", days) or days_int < 1:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    dt_value = to_float("dt", dt)
    if not 0.0 < dt_value <= 1.0:
        raise ValueError(f"dt must lie in (0, 1] days, got {dt!r}")
    return days_int, dt_value


def integrate_ode(rhs, y0, days, dt=1.0):
    """Integrate an ODE system with classical RK4 and non-negativity clipping.

    Parameters
    ----------
    rhs : callable
        Function ``rhs(y) -> dy/dt`` returning a numpy array.
    y0 : array-like
        Initial state.
    days : int
        Number of days to integrate.
    dt : float
        Output/step size in days; internally the day is split into
        ``round(1/dt)`` RK4 sub-steps.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)`` sampled at integer days.
    """
    days, dt = validate_time_settings(days, dt)
    steps = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        if not np.all(np.isfinite(y)):
            raise RuntimeError(f"numerical solution became unstable on day {day}")
        trajectory[day] = y
    return trajectory
