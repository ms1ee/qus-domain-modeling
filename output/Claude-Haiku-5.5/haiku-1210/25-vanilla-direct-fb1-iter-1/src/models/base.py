"""Shared helpers: parameter validation and fixed-step Runge-Kutta integration."""

from __future__ import annotations

import copy
import math
import numbers
from typing import Callable, Dict, Mapping, Sequence, Tuple

import numpy as np


def to_finite_float(value):
    """Return value as a finite float, or None if it is not a finite real number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def require_number(name: str, value) -> float:
    """Return value as float or raise ValueError describing the problem."""
    number = to_finite_float(value)
    if number is None:
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return number


def require_nonnegative(name: str, value) -> float:
    """Return value as float; raise ValueError if negative."""
    number = require_number(name, value)
    if number < 0:
        raise ValueError(f"negative value: {name} must be non-negative, got {number:g}")
    return number


def require_positive(name: str, value) -> float:
    """Return value as float; raise ValueError if not strictly positive."""
    number = require_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number:g}")
    return number


def merge_config(defaults: Mapping, config) -> Dict:
    """Merge a user configuration over defaults. config=None means defaults."""
    if config is None:
        return copy.deepcopy(dict(defaults))
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = copy.deepcopy(dict(defaults))
    merged.update(dict(config))
    return merged


def validate_time_parameters(days, dt) -> Tuple[int, float]:
    """Validate simulation length (days, integer) and step size dt (0 < dt <= 1, 1/dt integer)."""
    day_value = require_number("days", days)
    if day_value <= 0:
        raise ValueError(f"incorrect time parameter: days must be positive, got {day_value:g}")
    if day_value != int(day_value):
        raise ValueError(f"incorrect time parameter: days must be an integer, got {day_value:g}")
    dt_value = require_number("dt", dt)
    if dt_value <= 0:
        raise ValueError(f"incorrect time parameter: dt must be positive, got {dt_value:g}")
    if dt_value > 1:
        raise ValueError(f"incorrect time parameter: dt must not exceed 1 day, got {dt_value:g}")
    if abs(1.0 / dt_value - round(1.0 / dt_value)) > 1e-9:
        raise ValueError(f"incorrect time parameter: 1/dt must be an integer, got dt={dt_value:g}")
    return int(day_value), dt_value


def check_initial_conditions(N: float, compartments: Mapping[str, float]) -> None:
    """Ensure initial compartments are non-negative and sum to the population N."""
    for name, value in compartments.items():
        if value < 0:
            raise ValueError(f"abnormal initial condition: {name}={value:g} must be non-negative")
    total = float(sum(compartments.values()))
    if abs(total - N) > 1e-6:
        raise ValueError(
            f"abnormal initial condition: sum of initial compartments ({total:g}) must equal N={N:g}"
        )


def integrate_rk4(rhs: Callable[[np.ndarray], np.ndarray], y0: Sequence[float],
                  days: int, dt: float) -> np.ndarray:
    """Integrate dy/dt = rhs(y) with classical RK4 and return states at integer days.

    Returns an array of shape (days + 1, n_states); row d is the state at day d.
    """
    days = int(days)
    substeps = int(round(1.0 / dt))
    h = float(dt)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        y = np.maximum(y, 0.0)
        out[day] = y
    return out
