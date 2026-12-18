"""Shared numerical integrator and parameter-validation helpers for the models."""

import inspect
import math

import numpy as np


def merge_config(defaults, config):
    """Merge a user configuration over defaults; ``None`` means no overrides."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_number(name, value):
    """Return ``value`` as a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name, value):
    """Return ``value`` as a non-negative float or raise ValueError."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name, value):
    """Return ``value`` as a strictly positive float or raise ValueError."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_days(days):
    """Return the number of simulated days as a positive int."""
    number = require_number("days", days)
    if number < 1 or number != int(number):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    return int(number)


def require_time_step(dt):
    """Validate the integration time step (0 < dt <= 1 day)."""
    step = require_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return step


def steps_per_day(dt):
    """Return the number of integration steps per day for a valid dt.

    The count is round(1/dt), so the effective step is 1/count.
    """
    step = require_time_step(dt)
    return max(1, int(round(1.0 / step)))


def check_total(total, expected, name):
    """Ensure compartment totals match the total population."""
    if abs(total - expected) > 1e-6 * max(1.0, abs(expected)):
        raise ValueError(f"{name} must add up to N={expected}, got {total}")


def _takes_time_argument(func):
    """True if ``func`` takes two required positional arguments (t, y)."""
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    required = [
        p for p in signature.parameters.values()
        if p.default is inspect.Parameter.empty
        and p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                       inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    return len(required) >= 2


def rk4_integrate(derivative, y0, days, dt):
    """Integrate an ODE system with classical RK4 and record daily values.

    Args:
        derivative: callable f(y) or f(t, y) returning the time derivative.
        y0: initial state vector.
        days: number of simulated days.
        dt: integration step in days; the effective step is 1/round(1/dt).

    Returns:
        Array of shape (days + 1, n_states); row k is the state at day k.
    """
    steps = steps_per_day(dt)
    h = 1.0 / steps
    if _takes_time_argument(derivative):
        rhs = derivative
    else:
        def rhs(_t, y):
            return derivative(y)
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be a one-dimensional vector")
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(t, y)
            k2 = rhs(t + 0.5 * h, y + 0.5 * h * k1)
            k3 = rhs(t + 0.5 * h, y + 0.5 * h * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            t += h
        # Numerical noise can produce tiny negative values; clip them.
        y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical integration produced non-finite values")
    return out
