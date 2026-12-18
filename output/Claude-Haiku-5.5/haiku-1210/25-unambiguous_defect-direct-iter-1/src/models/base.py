"""Shared helpers: configuration merging, parameter validation and an RK4 integrator."""

from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Optional

import numpy as np


def merge_config(defaults: Mapping[str, Any], config: Optional[Mapping[str, Any]]) -> dict:
    """Return a new dict where values from ``config`` override ``defaults``.

    ``config=None`` returns a copy of the defaults.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping (dict) or None")
    merged.update(config)
    return merged


def require_finite(name: str, value: Any) -> float:
    """Convert ``value`` to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value: Any) -> float:
    """Validate that ``value`` is a finite number >= 0."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name: str, value: Any) -> float:
    """Validate that ``value`` is a finite number > 0."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def require_int(name: str, value: Any, minimum: int = 1) -> int:
    """Validate that ``value`` is an integer not smaller than ``minimum``."""
    number = require_finite(name, value)
    if number != int(number) or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def require_dt(dt: Any) -> float:
    """Validate the time step; it must lie in (0, 1] so that one day holds whole steps."""
    step = require_finite("dt", dt)
    if not 0.0 < step <= 1.0:
        raise ValueError(f"time step dt must lie in (0, 1], got {dt!r}")
    return step


def rk4_integrate(rhs: Callable[[float, np.ndarray], np.ndarray],
                  y0: Any, days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with classic fourth-order Runge-Kutta.

    The integrator takes ``round(1/dt)`` sub-steps per day and records the state
    at every integer day. The returned array has shape ``(days + 1, n_states)``.
    Negative values caused by round-off are clipped to zero.
    """
    steps_per_day = max(int(round(1.0 / dt)), 1)
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = np.asarray(rhs(t, y), dtype=float)
            k2 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
            k3 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
            k4 = np.asarray(rhs(t + h, y + h * k3), dtype=float)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    return out
