"""Common base class and numerical integrator for the compartmental models."""

from __future__ import annotations

from typing import Callable, Mapping, Optional

import numpy as np


class InfectiousDiseaseModel:
    """Base class holding the model name and the simulation duration in days."""

    def __init__(self, name: str, duration_days: int) -> None:
        self.name = str(name)
        self.duration_days = int(duration_days)


def merge_config(defaults: Mapping, overrides: Optional[Mapping] = None) -> dict:
    """Return a new dictionary with ``overrides`` applied on top of ``defaults``."""
    merged = dict(defaults)
    if overrides is not None:
        if not isinstance(overrides, Mapping):
            raise ValueError("config must be a mapping or None")
        merged.update(overrides)
    return merged


def integrate_daily(rhs: Callable[[float, np.ndarray], np.ndarray],
                    y0,
                    days: int,
                    per_day: int) -> np.ndarray:
    """Integrate an ODE system with classical RK4 and sample once per day.

    Parameters
    ----------
    rhs : callable(t, y) -> array
        Right-hand side of the ODE system.
    y0 : array-like
        Initial state at day 0.
    days : int
        Number of simulated days.
    per_day : int
        Number of RK4 sub-steps per day.

    Returns
    -------
    numpy.ndarray of shape (days + 1, len(y0)); row d holds the state at day d.
    Negative values produced by numerical error are clipped to zero.
    """
    step = 1.0 / per_day
    state = np.asarray(y0, dtype=float).copy()
    output = np.empty((days + 1, state.size), dtype=float)
    output[0] = state
    time = 0.0
    for day in range(1, days + 1):
        for _ in range(per_day):
            k1 = rhs(time, state)
            k2 = rhs(time + step / 2.0, state + step / 2.0 * k1)
            k3 = rhs(time + step / 2.0, state + step / 2.0 * k2)
            k4 = rhs(time + step, state + step * k3)
            state = state + step / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
            time += step
        output[day] = state
    return output
