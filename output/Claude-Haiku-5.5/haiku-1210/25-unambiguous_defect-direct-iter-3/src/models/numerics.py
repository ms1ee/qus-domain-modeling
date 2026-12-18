"""Shared numerical utilities for the compartmental models.

Provides parameter validation helpers and a fixed-step fourth-order
Runge-Kutta integrator whose output is sampled at integer days.
"""

import math

import numpy as np


def check_number(name, value, minimum=None, strict=False):
    """Return ``value`` as a float after validating it.

    Args:
        name: Parameter name used in error messages.
        value: Value to validate.
        minimum: Optional lower bound.
        strict: If True the value must be strictly greater than ``minimum``.

    Raises:
        ValueError: If the value is not numeric, not finite or out of range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict and number <= minimum:
            raise ValueError(f"{name} must be > {minimum}, got {number}")
        if not strict and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number}")
    return number


def check_time_settings(days, dt):
    """Validate simulation length and step size.

    Returns:
        Tuple ``(days_int, dt_float)``.
    """
    days_value = check_number("days", days, minimum=1)
    dt_value = check_number("dt", dt, minimum=0, strict=True)
    if dt_value > days_value:
        raise ValueError(f"dt ({dt_value}) must not exceed days ({days_value})")
    return int(round(days_value)), dt_value


def check_population(N, *compartments):
    """Check that all initial compartments are non-negative and sum to at most N.

    Raises:
        ValueError: On negative compartments or total exceeding N.
    """
    for value in compartments:
        if value < 0:
            raise ValueError(f"initial compartment values must be >= 0, got {value}")
    total = float(sum(compartments))
    if total > N * (1.0 + 1e-9) + 1e-9:
        raise ValueError(
            f"initial compartments sum to {total}, exceeding population N={N}"
        )
    return total


def rk4_integrate(deriv, y0, days, dt):
    """Integrate an ODE system with fixed-step RK4 and sample at integer days.

    Args:
        deriv: Callable ``deriv(t, y) -> ndarray``.
        y0: Initial state vector.
        days: Number of days (integer-valued).
        dt: Nominal step size in days.

    Returns:
        ndarray of shape (days + 1, len(y0)); row d is the state at day d.
    """
    days = int(days)
    n_steps = max(1, int(round(days / dt)))
    h = days / n_steps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((n_steps + 1, y.size))
    trajectory[0] = y
    t = 0.0
    for step in range(n_steps):
        k1 = deriv(t, y)
        k2 = deriv(t + h / 2.0, y + h / 2.0 * k1)
        k3 = deriv(t + h / 2.0, y + h / 2.0 * k2)
        k4 = deriv(t + h, y + h * k3)
        y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        # Compartment counts can never be negative.
        y = np.maximum(y, 0.0)
        if not np.all(np.isfinite(y)):
            raise RuntimeError("numerical integration diverged; try a smaller dt")
        t += h
        trajectory[step + 1] = y
    indices = np.clip(np.rint(np.arange(days + 1) / h).astype(int), 0, n_steps)
    return trajectory[indices]
