"""Shared numerical helpers and parameter validation for the epidemic models."""
import math

import numpy as np


def check_nonnegative(name, value):
    """Return ``value`` as float, raising ValueError if not finite and >= 0."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a finite non-negative number, "
                         f"got {number}")
    return number


def check_positive(name, value):
    """Return ``value`` as float, raising ValueError if not finite and > 0."""
    number = check_nonnegative(name, value)
    if number == 0:
        raise ValueError(f"{name} must be strictly positive, got 0")
    return number


def check_time_settings(days, dt):
    """Validate the simulation horizon (integer days) and step size.

    Returns ``(days_int, dt_float)``. ``dt`` is the step length in days and
    must lie in (0, 1].
    """
    try:
        days_int = int(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"days must be an integer, got {days!r}") from exc
    if days_int != float(days) or days_int < 1:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    dt_value = check_positive("dt", dt)
    if dt_value > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt_value}")
    return days_int, dt_value


def check_population(total_population, compartments):
    """Check that the initial compartments do not exceed the population."""
    population = check_positive("N", total_population)
    total = 0.0
    for name, value in compartments.items():
        total += check_nonnegative(name, value)
    if total > population * (1.0 + 1e-9):
        raise ValueError(f"initial compartments sum to {total}, exceeding "
                         f"N={population}")
    return population


def steps_per_day(dt):
    """Number of integration sub-steps needed per simulated day."""
    return max(1, int(round(1.0 / dt)))


def euler_daily(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(y)`` with explicit Euler, sampled daily.

    Returns an array of shape ``(days + 1, len(y0))``. Values are clipped at
    zero so that compartments never become negative.
    """
    n_sub = steps_per_day(dt)
    step = 1.0 / n_sub
    state = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, state.size))
    out[0] = state
    for day in range(1, days + 1):
        for _ in range(n_sub):
            state = np.maximum(state + step * rhs(state), 0.0)
        out[day] = state
    return out
