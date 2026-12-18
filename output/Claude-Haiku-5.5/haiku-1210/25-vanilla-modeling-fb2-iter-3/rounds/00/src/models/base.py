"""Shared base class, initial-condition completion and fixed-step RK4 integrator."""

from __future__ import annotations

from typing import Callable, Mapping, MutableMapping, Sequence

import numpy as np

from .validation import is_number


class BaseModel:
    """Common attributes of every simulation model (domain class ``Model``)."""

    def __init__(self, name: str, population_size: int,
                 simulation_days: int, time_step: float) -> None:
        self.name = name
        self.population_size = population_size
        self.simulation_days = simulation_days
        self.time_step = time_step


def complete_susceptible(cfg: MutableMapping, user_config: Mapping,
                         compartments: Sequence[str]) -> MutableMapping:
    """Set S0 = N - (other initial compartments) when the user did not supply S0."""
    if "S0" in user_config or not is_number(cfg.get("N")):
        return cfg
    others = sum(float(cfg[name]) for name in compartments if is_number(cfg.get(name)))
    cfg["S0"] = cfg["N"] - others
    return cfg


def integrate_rk4(derivative: Callable[[np.ndarray], np.ndarray],
                  initial_state: Sequence[float], days: int, dt: float,
                  nonnegative: bool = True) -> np.ndarray:
    """Integrate dy/dt = derivative(y) with fixed-step RK4.

    ``dt`` (0 < dt <= 1 day) sets the internal step: round(1/dt) sub-steps per day.
    Returns an array of shape (days + 1, n) sampled at integer days, starting at day 0.
    """
    if not is_number(days) or int(days) != days or days <= 0:
        raise ValueError(f"simulation days must be a positive integer, got {days}")
    if not is_number(dt) or not 0 < dt <= 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt}")
    days = int(days)
    substeps = max(1, int(round(1.0 / dt)))
    h = 1.0 / substeps
    state = np.asarray(initial_state, dtype=float).copy()
    history = np.empty((days + 1, state.size))
    history[0] = state
    for day in range(1, days + 1):
        for _ in range(substeps):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                state = np.maximum(state, 0.0)
        history[day] = state
    if not np.all(np.isfinite(history)):
        raise FloatingPointError("numerical integration diverged; check the parameter values")
    return history
