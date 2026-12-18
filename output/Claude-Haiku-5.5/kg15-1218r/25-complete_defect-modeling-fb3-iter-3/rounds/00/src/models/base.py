"""Common base class, parameter validation helpers and the RK4 integrator."""

from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Optional

import numpy as np


class EpidemicModel:
    """Base class holding attributes shared by all compartmental models.

    Attributes:
        name: Human-readable model name.
        N: Total population (positive integer).
        days: Number of simulated days (positive integer).
        dt: Integration step in days, 0 < dt <= 1.
        steps_per_day: Number of RK4 sub-steps per simulated day.
    """

    def __init__(self, name: str, total_population: Any,
                 simulation_days: Any, dt: Any = 1.0) -> None:
        self.name = str(name)
        self.N = check_positive_int("N", total_population)
        self.days = check_positive_int("days", simulation_days)
        self.dt = check_step_size(dt)
        self.steps_per_day = steps_per_day(self.dt)

    @property
    def total_population(self) -> int:
        """Alias of ``N``."""
        return self.N

    @property
    def simulation_days(self) -> int:
        """Alias of ``days``."""
        return self.days


def merge_config(defaults: Mapping[str, Any],
                 config: Optional[Mapping[str, Any]]) -> dict:
    """Return a new dict with ``config`` values overriding ``defaults``.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def _to_float(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_non_negative(name: str, value: Any) -> float:
    """Validate that a parameter is a finite, non-negative number."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name: str, value: Any) -> float:
    """Validate that a parameter is a finite, strictly positive number."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_positive_int(name: str, value: Any) -> int:
    """Validate that a parameter is an integer >= 1."""
    number = _to_float(name, value)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if number < 1:
        raise ValueError(f"{name} must be >= 1, got {value!r}")
    return int(number)


def check_step_size(dt: Any) -> float:
    """Validate an integration step size, 0 < dt <= 1 day."""
    value = check_positive("dt", dt)
    if value > 1.0:
        raise ValueError("dt must not exceed 1 day")
    return value


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day."""
    return max(1, int(round(1.0 / dt)))


def check_closed_population(total: float, population: float, label: str) -> None:
    """Ensure the initial compartments add up to the total population."""
    tolerance = 1e-6 * max(float(population), 1.0)
    if abs(total - population) > tolerance:
        raise ValueError(
            f"{label}: initial compartments sum to {total}, expected N={population}"
        )


def rk4_integrate(derivative: Callable[[np.ndarray], np.ndarray],
                  y0: Any, days: int, steps_per_day_count: int) -> np.ndarray:
    """Integrate an ODE system with classical fourth-order Runge-Kutta.

    Args:
        derivative: Function returning dy/dt for a state vector.
        y0: Initial state vector.
        days: Number of days to integrate.
        steps_per_day_count: RK4 sub-steps per day; step size is 1/steps.

    Returns:
        Array of shape (days + 1, len(y0)); row d holds the state on day d.

    Raises:
        RuntimeError: if the solution becomes non-finite (numerical instability).
    """
    state = np.asarray(y0, dtype=float).copy()
    h = 1.0 / steps_per_day_count
    trajectory = np.empty((days + 1, state.size), dtype=float)
    trajectory[0] = state
    for day in range(1, days + 1):
        for _ in range(steps_per_day_count):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        if not np.all(np.isfinite(state)):
            raise RuntimeError(f"numerical integration diverged on day {day}")
        trajectory[day] = state
    return trajectory
