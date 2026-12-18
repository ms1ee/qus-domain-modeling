"""Shared numerical helpers for the compartmental models."""
from __future__ import annotations

import math
import numbers
from typing import Callable

import numpy as np

MAX_TIME_STEP = 1.0


def validate_time_step(dt) -> None:
    """Raise ValueError unless 0 < dt <= 1 (dt is expressed in days)."""
    if not (isinstance(dt, numbers.Real) and math.isfinite(dt)
            and 0 < dt <= MAX_TIME_STEP):
        raise ValueError(
            f"[TIME_STEP_RANGE] time step dt must satisfy 0 < dt <= 1, got {dt!r}"
        )


def steps_per_day(dt) -> int:
    """Number of integration sub-steps used per simulated day."""
    validate_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(rhs: Callable[[np.ndarray], np.ndarray], y0,
                  days: int, dt: float) -> np.ndarray:
    """Integrate an autonomous ODE system with classical RK4.

    Returns an array of shape (days + 1, n_states) with one row per day,
    starting from day 0 (the initial condition). Compartments are clipped
    at zero to avoid tiny negative values from round-off.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


def basic_reproduction_number(beta: float, gamma: float) -> float:
    """Compute R0 = beta / gamma with explicit handling of gamma == 0.

    gamma == 0 means no recovery: R0 is reported as infinity when beta > 0
    and NaN when both rates are zero (0/0 is undefined).
    """
    if gamma == 0:
        return math.inf if beta > 0 else math.nan
    return float(beta) / float(gamma)
