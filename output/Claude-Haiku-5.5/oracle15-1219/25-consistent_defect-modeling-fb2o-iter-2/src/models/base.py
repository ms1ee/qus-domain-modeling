"""Shared base class, configuration merging and the RK4 integrator for the ODE models."""
from __future__ import annotations

from typing import Callable, Iterable, Optional

import numpy as np


class Model:
    """Base class holding the attributes common to every simulation model."""

    def __init__(self, name: str, duration_days: int, time_step: float = 1.0) -> None:
        self.name = name
        self.durationDays = int(duration_days)
        self.timeStep = float(time_step)


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per day for a time step dt (dt divides one day)."""
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(deriv: Callable[[np.ndarray], np.ndarray], y0: Iterable[float],
                  days: int, dt: float, nonneg: bool = True) -> np.ndarray:
    """Integrate dy/dt = deriv(y) with classical RK4 from day 0 to day `days`.

    Returns an array of shape (days + 1, n) with the state at every integer day.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(list(y0) if not isinstance(y0, np.ndarray) else y0, dtype=float).copy()
    out = np.zeros((int(days) + 1, y.size))
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonneg:
                y = np.maximum(y, 0.0)
        out[day] = y
    return out


def merge_config(defaults: dict, config: Optional[dict],
                 derived_from: Optional[list] = None) -> dict:
    """Merge user configuration over defaults.

    If S0 is not supplied by the user it is derived as N minus the other initial
    compartments listed in `derived_from`, so that the population stays consistent.
    """
    if config is not None and not isinstance(config, dict):
        raise ValueError("configuration must be a dictionary or None")
    user = dict(config or {})
    merged = dict(defaults)
    merged.update(user)
    if "S0" in defaults and "S0" not in user and derived_from:
        try:
            merged["S0"] = merged["N"] - sum(merged[k] for k in derived_from)
        except (TypeError, KeyError):
            pass  # validation will report the problem
    return merged
