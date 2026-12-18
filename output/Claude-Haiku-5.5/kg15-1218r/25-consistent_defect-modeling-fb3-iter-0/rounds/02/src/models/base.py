"""Shared base class and numerical helpers for the compartmental models."""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, Iterable, Optional, Sequence

import numpy as np


class EpidemicModel:
    """Common attributes shared by all compartmental epidemic models."""

    def __init__(self, name: str, duration_days: int, time_step: float = 1.0) -> None:
        self.name = str(name)
        self.duration_days = int(duration_days)
        self.time_step = float(time_step)

    def run_simulation(self) -> dict:
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation()")


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps per day for time step ``dt``.

    Raises:
        ValueError: if dt is not a finite number in (0, 1].
    """
    dt = float(dt)
    if not math.isfinite(dt) or dt <= 0.0 or dt > 1.0:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_ode(deriv: Callable[[np.ndarray], np.ndarray],
                  y0: Sequence[float], days: int, dt: float = 1.0) -> np.ndarray:
    """Integrate dy/dt = deriv(y) with classical RK4.

    Returns:
        Array of shape (days + 1, n) sampled at integer days (day 0 included).
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


def fill_default_susceptible(user_cfg: Dict[str, Any], cfg: Dict[str, Any],
                             other_keys: Iterable[str]) -> None:
    """Set S0 = N - sum(other compartments) when the user did not give S0."""
    if "S0" in user_cfg:
        return
    try:
        cfg["S0"] = float(cfg["N"]) - sum(float(cfg[k]) for k in other_keys)
    except (TypeError, ValueError):
        cfg["S0"] = None
