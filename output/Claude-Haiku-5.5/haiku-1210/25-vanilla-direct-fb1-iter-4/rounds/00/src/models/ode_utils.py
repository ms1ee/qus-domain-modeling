"""Shared numerical integration and parameter validation helpers."""

from __future__ import annotations

import math
from numbers import Real
from typing import Callable, Dict, Tuple

import numpy as np

COMPARTMENT_TOLERANCE = 1e-6


def validate_number(name: str, value, minimum: float | None = None,
                    strict: bool = False) -> float:
    """Validate that ``value`` is a finite real number above ``minimum``.

    Raises ``ValueError`` with a descriptive message when the check fails.
    """
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value}")
    if minimum is not None:
        if strict and value <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}, got {value}")
        if not strict and value < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def validate_time_params(days, dt) -> Tuple[int, float]:
    """Validate the simulation horizon and step size.

    ``days`` must be a positive integer, ``dt`` must be positive, not larger
    than one day, and must divide one day exactly (1/dt integer).
    """
    days = validate_number("days", days, 0, strict=True)
    dt = validate_number("dt", dt, 0, strict=True)
    if abs(days - round(days)) > 1e-9:
        raise ValueError(f"days must be an integer number of days, got {days}")
    if dt > 1.0 + 1e-12:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    steps_per_day = 1.0 / dt
    if abs(steps_per_day - round(steps_per_day)) > 1e-9:
        raise ValueError(f"1/dt must be an integer (dt={dt} does not divide one day)")
    return int(round(days)), dt


def validate_compartments(N: float, initial: Dict[str, float]) -> None:
    """Check that all initial compartments are non-negative and sum to N."""
    for name, value in initial.items():
        validate_number(name, value, 0)
    total = sum(float(v) for v in initial.values())
    if abs(total - N) > COMPARTMENT_TOLERANCE * max(N, 1.0):
        raise ValueError(
            f"initial compartments sum to {total:g}, which does not equal N={N:g}")


def integrate_daily(derivative: Callable[[np.ndarray], np.ndarray],
                    y0, days: int, dt: float) -> np.ndarray:
    """Integrate dy/dt = derivative(y) with classic RK4 steps of size ``dt``.

    Returns an array of shape (days + 1, len(y0)) holding the state at
    integer days 0..days. Values are clipped at zero to keep populations
    non-negative.
    """
    steps_per_day = int(round(1.0 / dt))
    h = float(dt)
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((days + 1, y.size))
    traj[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * h * k1)
            k3 = derivative(y + 0.5 * h * k2)
            k4 = derivative(y + h * k3)
            y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        traj[day] = y
    return traj
