"""Shared numerical helpers and parameter checks for the compartmental models."""

import math

import numpy as np


def check_number(name, value, *, allow_zero=True):
    """Convert ``value`` to float, requiring a finite and non-negative number.

    With ``allow_zero=False`` the value must be strictly positive.
    Raises ValueError with a descriptive message otherwise.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if number < 0 or (number == 0 and not allow_zero):
        bound = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be {bound}, got {value!r}")
    return number


def check_days(days):
    """Validate a positive integer number of simulated days."""
    number = check_number("days", days, allow_zero=False)
    if number != int(number):
        raise ValueError(f"days must be an integer, got {days!r}")
    return int(number)


def check_population(total_population, compartments):
    """Ensure the initial compartment sizes do not exceed the population."""
    total = sum(compartments.values())
    if total > total_population * (1.0 + 1e-9):
        raise ValueError(
            f"initial compartments sum to {total:g}, which exceeds N={total_population:g}"
        )


def rk4_integrate(derivatives, y0, days, dt):
    """Integrate an ODE system with a fixed-step fourth-order Runge-Kutta scheme.

    ``dt`` is the internal step size in days. The result has shape
    (days + 1, n_compartments) and contains the state at every integer day.
    Negative values caused by numerical error are clipped to zero.
    """
    state = np.asarray(y0, dtype=float).copy()
    n_sub = max(1, int(round(1.0 / dt)))
    h = 1.0 / n_sub
    trajectory = np.empty((int(days) + 1, state.size))
    trajectory[0] = state
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = derivatives(state)
            k2 = derivatives(state + 0.5 * h * k1)
            k3 = derivatives(state + 0.5 * h * k2)
            k4 = derivatives(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        state = np.maximum(state, 0.0)
        trajectory[day] = state
    return trajectory
