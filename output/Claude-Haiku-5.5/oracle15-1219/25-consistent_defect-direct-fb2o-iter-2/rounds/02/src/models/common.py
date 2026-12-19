"""Shared helpers: configuration merging, parameter validation and the daily integrator."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Callable, Dict, Iterable, Tuple

import numpy as np

TIME_TOLERANCE = 1e-9
POPULATION_TOLERANCE = 1e-6


def merge_config(defaults: Mapping[str, Any],
                 config: Mapping[str, Any] | None) -> Dict[str, Any]:
    """Return a new dict with ``defaults`` overridden by ``config``.

    ``None`` yields the defaults. Extra keys in ``config`` are kept.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(
            f"Configuration must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def _to_float(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise a descriptive ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Parameter '{name}' must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"Parameter '{name}' must be finite, got {number}")
    return number


def require_nonnegative(name: str, value: Any) -> float:
    """Validate that a parameter is a finite, non-negative number."""
    number = _to_float(name, value)
    if number < 0:
        raise ValueError(
            f"Parameter '{name}' must be non-negative, got {number}")
    return number


def require_positive(name: str, value: Any) -> float:
    """Validate that a parameter is a finite, strictly positive number."""
    number = _to_float(name, value)
    if number <= 0:
        raise ValueError(
            f"Parameter '{name}' must be strictly positive, got {number}")
    return number


def require_rate(name: str, value: Any, upper: float = 1.0) -> float:
    """Validate a rate lying in the closed interval [0, upper]."""
    number = require_nonnegative(name, value)
    if number > upper:
        raise ValueError(
            f"Parameter '{name}' is out of range: expected 0 <= {name} <= "
            f"{upper}, got {number}")
    return number


def validate_time_settings(days: Any, dt: Any) -> Tuple[int, float, int]:
    """Validate the simulation duration and step size.

    Returns ``(days, dt, steps_per_day)``. ``days`` must be a positive integer,
    ``dt`` must satisfy ``0 < dt <= 1`` and ``1/dt`` must be an integer.
    """
    try:
        days_f = float(days)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Time parameter 'days' must be a positive integer, got {days!r}"
        ) from exc
    if (not math.isfinite(days_f) or days_f < 1
            or not float(days_f).is_integer()):
        raise ValueError(
            f"Time parameter 'days' must be a positive integer, got {days!r}")
    try:
        dt_f = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Time parameter 'dt' must be a number, got {dt!r}") from exc
    if not math.isfinite(dt_f) or dt_f <= 0 or dt_f > 1:
        raise ValueError(
            f"Time parameter 'dt' must satisfy 0 < dt <= 1 day, got {dt!r}")
    steps = int(round(1.0 / dt_f))
    if steps < 1 or abs(steps * dt_f - 1.0) > TIME_TOLERANCE:
        raise ValueError(
            f"Time parameter 'dt'={dt!r} must divide one day evenly "
            "(1/dt must be an integer)")
    return int(days_f), dt_f, steps


def validate_population(N: Any, compartments: Mapping[str, Any]) -> float:
    """Check the total population and the initial compartment values.

    Every compartment must be non-negative, no larger than N, and the
    compartments must sum to N (conservation of population).
    """
    total_population = require_positive("N", N)
    total = 0.0
    for name, value in compartments.items():
        number = require_nonnegative(name, value)
        if number > total_population + POPULATION_TOLERANCE:
            raise ValueError(
                f"Abnormal initial condition: {name}={number} exceeds the "
                f"total population N={total_population}")
        total += number
    if abs(total - total_population) > POPULATION_TOLERANCE * max(
            1.0, total_population):
        raise ValueError(
            f"Abnormal initial conditions: initial compartments sum to "
            f"{total}, but N={total_population}")
    return total_population


def integrate_daily(rhs: Callable[[np.ndarray], np.ndarray],
                    y0: Iterable[float], days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with fixed-step RK4 and return daily samples.

    Parameters
    ----------
    rhs : callable returning the derivative vector for a state vector.
    y0 : initial state.
    days : number of days to simulate.
    dt : time step in days (must divide one day evenly).

    Returns
    -------
    numpy.ndarray of shape (days + 1, len(y0)); row ``d`` is day ``d``.
    """
    days, dt, steps = validate_time_settings(days, dt)
    h = 1.0 / steps
    y = np.asarray(list(y0), dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartments are counts; clip tiny negative numerical noise.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
