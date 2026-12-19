"""Base class, configuration merging, validation helpers and the RK4 integrator."""
from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any, Callable, Dict, Optional

import numpy as np

logger = logging.getLogger(__name__)

RhsFunction = Callable[[float, np.ndarray], np.ndarray]


class InfectiousDiseaseModel:
    """Common attributes shared by every infectious disease model."""

    def __init__(self, name: str, population_size: float, simulation_days: int) -> None:
        self.name = name
        self.population_size = population_size
        self.simulation_days = simulation_days


def merge_config(defaults: Mapping[str, Any], overrides: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Return a new configuration dict: defaults overridden by ``overrides``.

    Raises ValueError if ``overrides`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if overrides is None:
        return merged
    if not isinstance(overrides, Mapping):
        raise ValueError("configuration must be a mapping or None")
    unknown = set(overrides) - set(defaults)
    if unknown:
        logger.info("Extra configuration keys accepted: %s", sorted(unknown))
    merged.update(overrides)
    return merged


def to_finite_float(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_non_negative(name: str, value: Any) -> float:
    """Return ``value`` as float, raising ValueError when it is negative."""
    number = to_finite_float(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def require_positive(name: str, value: Any) -> float:
    """Return ``value`` as float, raising ValueError when it is not positive."""
    number = to_finite_float(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def require_days(value: Any) -> int:
    """Validate a simulation length in whole days (at least one day)."""
    number = to_finite_float("days", value)
    if number < 1.0 or not number.is_integer():
        raise ValueError(f"days must be a positive integer, got {value!r}")
    return int(number)


def require_dt(value: Any) -> float:
    """Validate the time step (0 < dt <= 1 day)."""
    number = to_finite_float("dt", value)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {value!r}")
    return number


def rk4_integrate(rhs: RhsFunction, y0: Any, days: int, dt: float) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and record it once per day.

    The effective step is ``1 / round(1 / dt)`` days so that every day boundary
    is hit exactly. Compartments are clipped at zero after each step.

    Returns an array of shape ``(days + 1, n_states)``.
    """
    y = np.asarray(y0, dtype=float).copy()
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(t, y)
            k2 = rhs(t + 0.5 * h, y + 0.5 * h * k1)
            k3 = rhs(t + 0.5 * h, y + 0.5 * h * k2)
            k4 = rhs(t + h, y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise RuntimeError("numerical integration diverged; try a smaller dt")
    return out
