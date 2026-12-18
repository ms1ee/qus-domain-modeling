"""Common base class, configuration helpers and the fixed-step RK4 integrator
shared by all compartmental models in this project."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Callable, Dict, Optional

import numpy as np


def merge_config(defaults: Mapping[str, Any], config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Overlay a user configuration on the default values."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a mapping, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def to_float(value: Any, name: str, minimum: Optional[float] = None, inclusive: bool = True) -> float:
    """Convert to a finite float and check the lower bound."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a real number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if inclusive and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number}")
        if not inclusive and number <= minimum:
            raise ValueError(f"{name} must be > {minimum}, got {number}")
    return number


def to_int(value: Any, name: str, minimum: Optional[int] = None) -> int:
    """Convert to an integer (integral values only) and check the lower bound."""
    number = to_float(value, name)
    if not number.is_integer():
        raise ValueError(f"{name} must be an integer, got {value!r}")
    result = int(number)
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {result}")
    return result


class EpidemicModel:
    """Base class holding the common settings and a fixed-step RK4 solver.

    Attributes
    ----------
    model_name : str
    N : int
        Total population.
    days : int
        Simulation length in days; outputs contain ``days + 1`` daily values.
    dt : float
        Requested time step in days. The integrator uses
        ``1 / round(1 / dt)`` days per RK4 step.
    """

    def __init__(self, model_name: str, total_population: Any, simulation_days: Any, time_step: Any) -> None:
        self.model_name = str(model_name)
        self.N = to_int(total_population, "total population", minimum=1)
        self.days = to_int(simulation_days, "simulation days", minimum=1)
        self.dt = to_float(time_step, "time step", minimum=0.0, inclusive=False)
        if self.dt > 1.0:
            raise ValueError("time step must not exceed one day")

    @property
    def simulation_days(self) -> int:
        return self.days

    @property
    def time_step(self) -> float:
        return self.dt

    @property
    def total_population(self) -> int:
        return self.N

    def _time_axis(self) -> np.ndarray:
        """Daily time stamps from day 0 to day ``days``."""
        return np.arange(self.days + 1, dtype=float)

    def _integrate(self, rhs: Callable[[np.ndarray], np.ndarray], y0: Any) -> np.ndarray:
        """Integrate ``dy/dt = rhs(y)`` and return the state at each whole day.

        Returns
        -------
        numpy.ndarray
            Array of shape ``(days + 1, n_states)``.
        """
        y = np.asarray(y0, dtype=float).copy()
        if y.ndim != 1:
            raise ValueError("initial state must be one-dimensional")
        if not np.all(np.isfinite(y)) or np.any(y < 0.0):
            raise ValueError("initial state must be finite and non-negative")
        sub = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / sub
        out = np.empty((self.days + 1, y.size), dtype=float)
        out[0] = y
        for day in range(1, self.days + 1):
            for _ in range(sub):
                k1 = rhs(y)
                k2 = rhs(y + 0.5 * h * k1)
                k3 = rhs(y + 0.5 * h * k2)
                k4 = rhs(y + h * k3)
                y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
                y = np.maximum(y, 0.0)
            out[day] = y
        if not np.all(np.isfinite(out)):
            raise FloatingPointError("numerical integration diverged; reduce the time step")
        return out
