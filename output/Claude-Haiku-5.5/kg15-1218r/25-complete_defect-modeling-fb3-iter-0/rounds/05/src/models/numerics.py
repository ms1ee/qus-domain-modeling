"""Shared numerical helpers used by all compartmental models.

Provides argument validation utilities and a fixed-step fourth-order
Runge-Kutta (RK4) integrator that returns the state once per day.
"""

import math

import numpy as np


def _to_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value}")
    return number


def check_positive(name, value):
    """Return ``value`` as float after checking that it is strictly positive."""
    number = _to_float(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {value}")
    return number


def check_nonnegative(name, value):
    """Return ``value`` as float after checking that it is >= 0."""
    number = _to_float(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be >= 0, got {value}")
    return number


def check_time_settings(days, dt):
    """Validate the simulation length (integer days) and time step.

    Returns ``(days, dt)`` with days as ``int`` and dt as ``float``.
    The time step must lie in (0, 1] days.
    """
    days_value = _to_float("days", days)
    if days_value < 1 or not days_value.is_integer():
        raise ValueError(f"days must be a positive integer, got {days}")
    dt_value = check_positive("dt", dt)
    if dt_value > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    return int(days_value), dt_value


def check_closed_population(population, compartments):
    """Raise ValueError unless the compartments add up to the population."""
    total = float(sum(compartments))
    if abs(total - population) > 1e-6 * max(1.0, population):
        raise ValueError(
            f"initial compartments sum to {total}, expected N={population}"
        )


def rk4_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(y)`` with fixed-step RK4.

    Parameters
    ----------
    rhs : callable
        Function mapping a state array to its time derivative array.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Step size in days; ``1/dt`` steps are taken per day (rounded).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states) with the state at each day.
    """
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out[day + 1] = y
    return out
