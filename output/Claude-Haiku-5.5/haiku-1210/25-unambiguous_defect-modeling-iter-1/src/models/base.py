"""Shared numerical helpers and parameter checks for the epidemic models."""

from __future__ import annotations

from typing import Callable, Mapping, Sequence

import numpy as np

COMPARTMENT_SUM_TOL = 1e-6


def merge_config(defaults: Mapping, config: Mapping | None) -> dict:
    """Return a new dictionary with ``defaults`` overridden by ``config``.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError("configuration must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_finite(name: str, value) -> float:
    """Convert ``value`` to float and make sure it is finite."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value) -> float:
    """Validate that a parameter is a finite, non-negative number."""
    number = require_finite(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {number}")
    return number


def require_positive(name: str, value) -> float:
    """Validate that a parameter is a finite, strictly positive number."""
    number = require_finite(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {number}")
    return number


def validate_time_settings(days, dt) -> tuple[int, float]:
    """Validate the simulation length (days) and the time step (dt, in days).

    Returns:
        (days as int, dt as float)
    """
    day_count = require_finite("days", days)
    if day_count < 1 or day_count != int(day_count):
        raise ValueError(f"days must be a positive integer, got {days}")
    step = require_positive("dt", dt)
    if step > 1:
        raise ValueError(f"dt must not exceed 1 day, got {dt}")
    return int(day_count), step


def check_population_sum(population: float, compartments: Mapping[str, float]) -> None:
    """Ensure the initial compartments add up to the total population."""
    total = sum(float(value) for value in compartments.values())
    if abs(total - population) > COMPARTMENT_SUM_TOL * max(1.0, float(population)):
        raise ValueError(f"initial compartments sum to {total}, but N={population}")


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system with the classical fourth-order Runge-Kutta method.

    The state is recorded once per day.  Each day is split into
    ``round(1/dt)`` equal sub-steps (at least one).  Compartments are clipped
    at zero after every step to avoid tiny negative values from round-off.

    Returns:
        Array of shape (days + 1, n_compartments).
    """
    steps = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    trajectory = np.empty((days + 1, y.size), dtype=float)
    trajectory[0] = y
    for day in range(days):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        trajectory[day + 1] = y
    return trajectory
