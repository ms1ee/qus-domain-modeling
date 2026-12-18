"""Shared base class and numerical helpers for the compartmental models."""

from __future__ import annotations

from typing import Callable, Mapping, Optional

import numpy as np


class EpidemicModel:
    """Base class holding attributes common to all compartmental models."""

    def __init__(self, name: str, population_size: int, simulation_days: int, time_step: float) -> None:
        self.name = name
        self.population_size = population_size
        self.simulation_days = simulation_days
        self.time_step = time_step

    def time_axis(self) -> np.ndarray:
        """Return the day index array 0..simulation_days (inclusive)."""
        return np.arange(self.simulation_days + 1, dtype=float)

    def run_simulation(self) -> dict:
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation")


def merge_config(defaults: Mapping[str, object], config: Optional[Mapping[str, object]]) -> dict:
    """Return a new dict with `config` values overriding `defaults`."""
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise TypeError("config must be a mapping or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def default_susceptible(total: object, *others: object) -> float:
    """Susceptible count N - (sum of other compartments); NaN if inputs are not numeric."""
    try:
        return float(total) - sum(float(o) for o in others)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return float("nan")


def substeps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for a time step dt."""
    if not (0 < dt <= 1):
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0: object,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate dy/dt = rhs(y) with classical RK4 and sample once per day.

    Returns an array of shape (days + 1, n). Values are clipped at zero after
    each step to keep compartment counts physical.
    """
    n_sub = substeps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
