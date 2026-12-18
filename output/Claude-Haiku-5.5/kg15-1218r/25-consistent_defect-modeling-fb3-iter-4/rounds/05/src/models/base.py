"""Shared helpers for the epidemic models: validation and the daily RK4 integrator."""
from __future__ import annotations

import math
from typing import Callable

import numpy as np


def validate_time_settings(days, dt) -> tuple[int, float]:
    """Validate the simulation length (days) and the internal time step (dt).

    Returns the normalised (int days, float dt). Raises ValueError otherwise.
    """
    try:
        d = float(days)
        t = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"time parameters must be numeric (days={days!r}, dt={dt!r})"
        ) from exc
    if not math.isfinite(d) or d < 1 or d != int(d):
        raise ValueError(f"simulation days must be a positive integer, got {days!r}")
    if not math.isfinite(t) or not 0 < t <= 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1, got {dt!r}")
    return int(d), t


def require_non_negative(name: str, value) -> float:
    """Return value as float or raise ValueError if it is not finite and >= 0."""
    try:
        val = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric, got {value!r}") from exc
    if not math.isfinite(val) or val < 0:
        raise ValueError(f"{name} must be a finite non-negative number, got {val}")
    return val


def steps_per_day(dt) -> int:
    """Number of internal integration sub-steps per simulated day."""
    _, step = validate_time_settings(1, dt)
    return max(1, int(round(1.0 / step)))


def integrate_daily(rhs: Callable[[np.ndarray], np.ndarray], y0, days: int, dt: float) -> np.ndarray:
    """Fourth-order Runge-Kutta integration sampled once per day.

    Returns an array of shape (days + 1, n_states); row k is the state at day k.
    Components are clamped at zero to keep compartment sizes physical.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


class EpidemicModel:
    """Base class holding the common simulation settings of all epidemic models."""

    def __init__(self, name: str, simulation_days, time_step=1.0) -> None:
        self.name = str(name)
        self.simulation_days, self.time_step = validate_time_settings(simulation_days, time_step)
