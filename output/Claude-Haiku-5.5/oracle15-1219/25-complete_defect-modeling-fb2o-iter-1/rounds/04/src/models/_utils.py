"""Shared helpers for the compartmental model implementations."""

import math

import numpy as np


def check_positive(name, value, allow_zero=False):
    """Return ``value`` as a float after checking it is finite and positive.

    Args:
        name: Parameter name used in error messages.
        value: Value to check.
        allow_zero: If True, zero is accepted (non-negative check).

    Raises:
        ValueError: If the value is not numeric, not finite or out of range.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number}")
    if number < 0 or (number == 0 and not allow_zero):
        bound = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be {bound}, got {number}")
    return number


def check_days(days):
    """Return the simulation length as a positive integer."""
    try:
        value = int(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days must be an integer, got {days!r}") from exc
    if value < 1:
        raise ValueError(f"days must be at least 1, got {value}")
    return value


def steps_per_day(dt):
    """Return the number of integration steps per day for step size ``dt``.

    Raises:
        ValueError: If 1/dt is not a positive integer.
    """
    dt = check_positive("dt", dt)
    steps = int(round(1.0 / dt))
    if steps < 1 or abs(steps * dt - 1.0) > 1e-9:
        raise ValueError(f"dt must evenly divide one day (1/dt integer), got {dt}")
    return steps


def check_compartment_sum(population, parts, label="compartments"):
    """Verify that the initial compartments add up to the total population."""
    total = float(sum(parts))
    if abs(total - population) > 1e-6 * max(population, 1.0):
        raise ValueError(
            f"{label} sum to {total}, which does not equal N = {population}"
        )


def integrate_rk4(deriv, y0, days, dt, nonnegative=True):
    """Integrate an ODE system with fixed-step RK4 and sample once per day.

    Args:
        deriv: Callable mapping a state vector to its time derivative.
        y0: Initial state vector.
        days: Number of days to simulate.
        dt: Integration step in days (1/dt must be an integer).
        nonnegative: Clip states at zero after each step if True.

    Returns:
        Array of shape (days + 1, len(y0)); row k is the state on day k.
    """
    steps = steps_per_day(dt)
    h = float(dt)
    state = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, state.size))
    out[0] = state
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = deriv(state)
            k2 = deriv(state + 0.5 * h * k1)
            k3 = deriv(state + 0.5 * h * k2)
            k4 = deriv(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                state = np.maximum(state, 0.0)
        out[day] = state
    return out
