"""Shared validation helpers and the fourth-order Runge-Kutta integrator.

The compartment models integrate their ODEs with the same RK4 scheme. Results
are recorded once per day, so every returned array has ``days + 1`` entries
(day 0 up to day ``days``). ``dt`` is the integration step in days; if 1/dt is
not an integer the step is rounded to the nearest 1/n day.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, Sequence, Tuple

import numpy as np


def to_finite_float(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ValueError naming the parameter."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"parameter '{name}' must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"parameter '{name}' must be a finite number, got {value!r}")
    return number


def require_non_negative(name: str, value) -> float:
    """Return ``value`` as float, rejecting negative numbers."""
    number = to_finite_float(name, value)
    if number < 0:
        raise ValueError(f"parameter '{name}' must be non-negative, got {number:g}")
    return number


def require_positive(name: str, value) -> float:
    """Return ``value`` as float, rejecting zero and negative numbers."""
    number = to_finite_float(name, value)
    if number <= 0:
        raise ValueError(f"parameter '{name}' must be positive, got {number:g}")
    return number


def require_time_settings(days, dt) -> Tuple[int, float]:
    """Validate the simulation length (days) and integration step (dt)."""
    day_count = to_finite_float("days", days)
    if day_count <= 0 or day_count != int(day_count):
        raise ValueError(
            f"incorrect time parameter: days must be a positive integer, got {days!r}"
        )
    step = to_finite_float("dt", dt)
    if not 0.0 < step <= 1.0:
        raise ValueError(f"incorrect time parameter: dt must satisfy 0 < dt <= 1, got {dt!r}")
    return int(day_count), step


def require_population_balance(compartments: Dict[str, float], population: float) -> None:
    """Ensure the initial compartments add up to the total population."""
    total = sum(compartments.values())
    if abs(total - population) > 1e-6 * max(1.0, population):
        parts = ", ".join(f"{key}={value:g}" for key, value in compartments.items())
        raise ValueError(
            f"abnormal initial conditions: compartments ({parts}) sum to {total:g}, "
            f"but N={population:g}"
        )


def steps_per_day(dt: float) -> int:
    """Number of RK4 steps that make up one simulated day."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    rhs: Callable[[float, np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate ``dy/dt = rhs(t, y)`` with RK4 and sample once per day.

    Returns an array of shape ``(days + 1, len(y0))``. Values are clipped at
    zero to keep compartment counts non-negative.
    """
    per_day = steps_per_day(dt)
    h = 1.0 / per_day
    state = np.asarray(y0, dtype=float).copy()
    output = np.empty((days + 1, state.size), dtype=float)
    output[0] = state
    t = 0.0
    for step in range(1, days * per_day + 1):
        k1 = rhs(t, state)
        k2 = rhs(t + h / 2.0, state + h / 2.0 * k1)
        k3 = rhs(t + h / 2.0, state + h / 2.0 * k2)
        k4 = rhs(t + h, state + h * k3)
        state = state + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        state = np.maximum(state, 0.0)
        t = step * h
        if step % per_day == 0:
            output[step // per_day] = state
    return output
