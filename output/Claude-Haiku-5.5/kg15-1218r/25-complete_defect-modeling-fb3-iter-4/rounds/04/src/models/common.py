"""Shared validation and numerical helpers used by the epidemic models."""
from __future__ import annotations

import math
from typing import Callable, Mapping

import numpy as np

SUM_TOLERANCE = 1e-6


def merge_config(defaults: Mapping, config) -> dict:
    """Return a dict with ``config`` values overriding ``defaults``."""
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_number(name: str, value, minimum: float = 0.0, strict: bool = False) -> float:
    """Validate that ``value`` is a finite number >= minimum (> if strict)."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number}")
    if number < minimum or (strict and number == minimum):
        bound = "greater than" if strict else "at least"
        raise ValueError(f"{name} must be {bound} {minimum}, got {number}")
    return number


def check_days(days) -> int:
    """Validate the simulation length in days."""
    value = check_number("days", days, minimum=1.0)
    if not float(value).is_integer():
        raise ValueError(f"days must be an integer, got {days}")
    return int(value)


def check_dt(dt) -> float:
    """Validate the integration step (fraction of a day, 1/dt must be integer)."""
    value = check_number("dt", dt, minimum=0.0, strict=True)
    if value > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value}")
    if abs(round(1.0 / value) * value - 1.0) > 1e-9:
        raise ValueError(f"1/dt must be an integer, got dt={value}")
    return value


def check_compartments(N: float, values: Mapping) -> None:
    """Ensure all initial compartments are non-negative and sum to N."""
    total = 0.0
    for name, value in values.items():
        total += check_number(name, value)
    if abs(total - N) > SUM_TOLERANCE * max(N, 1.0):
        raise ValueError(f"initial compartments sum to {total:g}, but N = {N:g}")


def integrate_fixed_step(rhs: Callable, y0, days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with fixed-step RK4 and record once per day.

    Args:
        rhs: function f(y) -> dy/dt (numpy array).
        y0: initial state vector.
        days: number of simulated days.
        dt: integration step in days (1/dt must be an integer).

    Returns:
        Array of shape (days + 1, n_states); row k is the state at day k.
    """
    steps = int(round(1.0 / dt))
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)  # compartments cannot become negative
        if not np.all(np.isfinite(y)):
            raise RuntimeError("numerical integration became unstable; reduce dt")
        out[day] = y
    return out
