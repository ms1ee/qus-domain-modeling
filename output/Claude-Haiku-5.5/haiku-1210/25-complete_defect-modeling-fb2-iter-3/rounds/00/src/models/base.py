"""Shared base class and numerical helpers for the compartmental epidemic models."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Callable, Optional

import numpy as np

from validation import check_integer, check_time_step

logger = logging.getLogger(__name__)

Derivative = Callable[[float, np.ndarray], np.ndarray]


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return a copy of ``defaults`` updated with the recognised keys of ``config``."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError(f"configuration must be a mapping or None, got {type(config).__name__}")
    unknown = sorted(str(key) for key in config if key not in defaults)
    if unknown:
        logger.warning("ignoring unknown configuration keys: %s", ", ".join(unknown))
    for key in defaults:
        if key in config:
            merged[key] = config[key]
    return merged


def rk4_daily(derivative: Derivative, initial_state, days: int,
              steps_per_day: int) -> np.ndarray:
    """Integrate an ODE with classical RK4 and return the state at every whole day.

    The returned array has shape (days + 1, n_states). Negative values produced by
    numerical error are clipped to zero.
    """
    state = np.asarray(initial_state, dtype=float).copy()
    if state.ndim != 1 or not np.all(np.isfinite(state)):
        raise ValueError("initial state must be a finite one-dimensional vector")
    if np.any(state < 0):
        raise ValueError("initial state must be non-negative")
    h = 1.0 / steps_per_day
    history = np.empty((days + 1, state.size), dtype=float)
    history[0] = state
    t = 0.0
    for step in range(1, days * steps_per_day + 1):
        k1 = derivative(t, state)
        k2 = derivative(t + h / 2.0, state + h / 2.0 * k1)
        k3 = derivative(t + h / 2.0, state + h / 2.0 * k2)
        k4 = derivative(t + h, state + h * k3)
        state = np.maximum(state + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        t = step * h
        if step % steps_per_day == 0:
            history[step // steps_per_day] = state
    return history


class EpidemicModel:
    """Common attributes and integration helpers of the compartmental models."""

    def __init__(self, name: str, population: int, simulation_days: int,
                 time_step: float = 1.0) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("model name must be a non-empty string")
        self.name = name
        self.population = check_integer("population", population, minimum=1)
        self.simulation_days = check_integer("simulation_days", simulation_days, minimum=1)
        self.time_step = check_time_step("time_step", time_step)
        self.steps_per_day = int(round(1.0 / self.time_step))

    def integrate(self, derivative: Derivative, initial_state) -> np.ndarray:
        """Integrate over ``simulation_days`` and return daily samples."""
        return rk4_daily(derivative, initial_state, self.simulation_days, self.steps_per_day)

    def time_axis(self) -> np.ndarray:
        """Return the day numbers 0 .. simulation_days as floats."""
        return np.arange(self.simulation_days + 1, dtype=float)
