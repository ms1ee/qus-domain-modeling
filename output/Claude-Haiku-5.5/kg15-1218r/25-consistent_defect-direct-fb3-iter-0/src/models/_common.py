"""Shared helpers: parameter validation, error collection and RK4 integration."""

import math
import numbers

import numpy as np


class ConfigErrors:
    """Collect every validation problem so they can be reported together."""

    def __init__(self):
        self.messages = []

    def run(self, check):
        """Call ``check()``; return its value, or record the ValueError message and return None."""
        try:
            return check()
        except (ValueError, TypeError) as exc:
            self.messages.append(str(exc))
            return None

    def raise_if_any(self, context):
        """Raise one ValueError summarising all collected problems."""
        if self.messages:
            raise ValueError(f"{context}: " + " | ".join(self.messages))


def check_number(name, value, minimum=None, maximum=None, strict_min=False):
    """Validate a finite real number with optional bounds. Returns it as float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"Parameter '{name}' must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"Parameter '{name}' must be finite, got {value}")
    if minimum is not None:
        if strict_min and value <= minimum:
            raise ValueError(f"Parameter '{name}' must be greater than {minimum}, got {value}")
        if not strict_min and value < minimum:
            raise ValueError(
                f"Parameter '{name}' is negative: it must be non-negative (>= {minimum}), "
                f"got {value}")
    if maximum is not None and value > maximum:
        raise ValueError(f"Parameter '{name}' is out of range (must be <= {maximum}), got {value}")
    return value


def check_int(name, value, minimum=0):
    """Validate an integer no smaller than ``minimum``. Returns it as int.

    Integer-valued floats such as 100.0 are accepted as whole numbers.
    """
    if isinstance(value, bool):
        raise ValueError(f"Parameter '{name}' must be an integer, got {value!r}")
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        value = int(value)
    if not isinstance(value, numbers.Integral):
        raise ValueError(f"Parameter '{name}' must be an integer, got {value!r}")
    if value < minimum:
        raise ValueError(f"Parameter '{name}' must be >= {minimum}, got {value}")
    return int(value)


def check_days(days):
    """Validate the simulation length (a positive whole number of days)."""
    return check_int("days (time parameter)", days, minimum=1)


def steps_per_day(dt):
    """Validate the time step ``dt`` (0 < dt <= 1 day) and return the number of RK4 steps per day.

    ``dt`` is rounded so that an integer number of steps fits in one day.
    """
    dt = check_number("dt (time step)", dt, minimum=0.0, strict_min=True, maximum=1.0)
    return max(1, int(round(1.0 / dt)))


def check_population(total_population, components):
    """Check that the initial compartments sum to the total population."""
    names = list(components)
    total = float(sum(components[name] for name in names))
    tolerance = 1e-6 * max(1.0, float(total_population))
    if abs(total - float(total_population)) > tolerance:
        raise ValueError(
            f"Abnormal initial conditions: {' + '.join(names)} = {total:g} "
            f"but N = {float(total_population):g}")


def integrate_daily(derivative, y0, days, steps):
    """Integrate ``dy/dt = derivative(y)`` with fixed-step RK4 and record one row per day.

    Returns an array of shape (days + 1, len(y0)); row k is the state at day k.
    Negative values produced by numerical error are clipped to zero.
    """
    y = np.asarray(y0, dtype=float).copy()
    h = 1.0 / steps
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
