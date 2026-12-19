"""Shared helpers for the compartment and spatial models.

Provides parameter validation primitives and a fixed-step Runge-Kutta 4
integrator that returns daily samples.
"""

import math

import numpy as np


def is_finite_number(value):
    """Return True if value is a finite real number (booleans are rejected)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def check_number(errors, name, value, minimum=None, maximum=None):
    """Record an error if value is not finite or lies outside [minimum, maximum]."""
    if not is_finite_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return False
    if minimum is not None and value < minimum:
        errors.append(f"{name} must be >= {minimum}, got {value} (negative/invalid value)")
        return False
    if maximum is not None and value > maximum:
        errors.append(f"{name}={value} is out of the valid range [{minimum}, {maximum}]")
        return False
    return True


def check_positive(errors, name, value):
    """Record an error if value is not a finite number greater than zero."""
    if not is_finite_number(value):
        errors.append(f"{name} must be a finite number, got {value!r}")
        return False
    if value <= 0:
        errors.append(f"{name} must be positive, got {value} (abnormal value)")
        return False
    return True


def check_time(errors, days, dt):
    """Validate simulation length (positive integer days) and step size dt in (0, 1]."""
    if not is_finite_number(days) or days <= 0 or float(days) != int(days):
        errors.append(f"days must be a positive integer, got {days!r} (incorrect time parameter)")
    if not is_finite_number(dt) or not 0 < dt <= 1:
        errors.append(f"dt must lie in (0, 1] days, got {dt!r} (incorrect time parameter)")
    elif abs(1.0 / dt - round(1.0 / dt)) > 1e-9:
        errors.append(f"1/dt must be an integer number of sub-steps, got dt={dt}")


def check_initial_conditions(errors, N, initial):
    """Validate initial compartment counts: finite, non-negative and summing to N."""
    valid = True
    for name, value in initial.items():
        if not is_finite_number(value):
            errors.append(f"initial condition {name} must be a finite number, got {value!r}")
            valid = False
        elif value < 0:
            errors.append(f"initial condition {name} must be non-negative, got {value} "
                          "(abnormal initial condition)")
            valid = False
    if valid and is_finite_number(N):
        total = float(sum(initial.values()))
        if abs(total - N) > 1e-6 * max(1.0, abs(N)):
            errors.append(f"initial conditions must sum to N={N}, got {total} "
                          "(abnormal initial conditions)")


def raise_if_errors(errors):
    """Raise ValueError with all collected messages if any error exists."""
    if errors:
        raise ValueError("Invalid parameters: " + "; ".join(errors))


def steps_per_day(dt):
    """Return the number of RK4 sub-steps per day for a step size dt in (0, 1]."""
    errors = []
    check_time(errors, 1, dt)
    raise_if_errors(errors)
    return int(round(1.0 / dt))


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) from day 0 to day `days` with fixed-step RK4.

    Returns an array of shape (days + 1, len(y0)) containing the state at
    each integer day. Values are clipped at zero to keep counts physical.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((int(days) + 1, y.size))
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        out[day] = y
    return out
