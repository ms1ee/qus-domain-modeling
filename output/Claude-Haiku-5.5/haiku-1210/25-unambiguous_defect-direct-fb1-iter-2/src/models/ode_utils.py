"""Shared numerical utilities for the deterministic compartmental models.

Provides parameter validation helpers and a fixed-step fourth-order
Runge-Kutta integrator that records the state once per day.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence, Tuple

import numpy as np


def check_float(
    name: str,
    value: Any,
    minimum: float | None = None,
    strict_min: bool = False,
) -> float:
    """Convert ``value`` to a finite float and check its lower bound.

    Raises:
        ValueError: if the value is not numeric, not finite or below ``minimum``.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if minimum is not None:
        too_small = number <= minimum if strict_min else number < minimum
        if too_small:
            operator = ">" if strict_min else ">="
            raise ValueError(f"{name} must be {operator} {minimum}, got {number}")
    return number


def validate_time_settings(days: Any, dt: Any) -> Tuple[int, float]:
    """Validate the simulation length (days) and the step size dt (days).

    Returns:
        (number of days as int, dt as float)
    """
    days_f = check_float("days", days, minimum=1.0)
    dt_f = check_float("dt", dt, minimum=0.0, strict_min=True)
    if dt_f > 1.0:
        raise ValueError(f"dt must be in (0, 1] days, got {dt_f}")
    return int(round(days_f)), dt_f


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day."""
    return max(1, int(round(1.0 / dt)))


def rk4_step(
    func: Callable[[float, np.ndarray], np.ndarray],
    t: float,
    y: np.ndarray,
    h: float,
) -> np.ndarray:
    """Advance the state ``y`` by one classic RK4 step of size ``h``."""
    k1 = func(t, y)
    k2 = func(t + 0.5 * h, y + 0.5 * h * k1)
    k3 = func(t + 0.5 * h, y + 0.5 * h * k2)
    k4 = func(t + h, y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def integrate_daily(
    func: Callable[[float, np.ndarray], Sequence[float]],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system and record the state at every whole day.

    Args:
        func: right-hand side f(t, y) returning dy/dt.
        y0: initial state.
        days: number of simulated days.
        dt: step size in days (0 < dt <= 1).

    Returns:
        Array of shape (days + 1, len(y0)).
    """
    y = np.array(y0, dtype=float)
    spd = steps_per_day(dt)
    h = 1.0 / spd
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(spd):
            y = rk4_step(lambda tt, yy: np.asarray(func(tt, yy), dtype=float), t, y, h)
            y = np.maximum(y, 0.0)  # compartments cannot become negative
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise ValueError("numerical integration produced non-finite values; check parameters")
    return out
