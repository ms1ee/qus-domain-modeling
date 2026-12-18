"""Shared numerical helpers for the compartmental models.

The helpers implement a fixed-step fourth-order Runge-Kutta integrator that
returns the state at every integer day, plus small utilities used by all
models (derived initial conditions, conservation checks, safe ratios).
"""

from __future__ import annotations

import math

import numpy as np


def steps_per_day(dt: float) -> int:
    """Return the number of integration sub-steps per simulated day."""
    if dt <= 0:
        raise ValueError(f"dt must be positive, got {dt}")
    return max(1, int(round(1.0 / dt)))


def integrate_rk4(rhs, y0, days: int, dt: float) -> np.ndarray:
    """Integrate ``dy/dt = rhs(y)`` and sample the state once per day.

    Parameters
    ----------
    rhs : callable
        Function mapping a state vector to its derivative vector.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Integration step in days (1/dt must be an integer).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row ``d`` is the state at day ``d``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    days = int(days)
    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(rhs(y), dtype=float)
            k2 = np.asarray(rhs(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(rhs(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(rhs(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clamp numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


def safe_ratio(numerator: float, denominator: float) -> float:
    """Divide without raising: returns +inf for x/0 with x>0, NaN for 0/0."""
    if denominator == 0:
        return math.inf if numerator > 0 else math.nan
    return float(numerator) / float(denominator)


def conservation_error(trajectory: np.ndarray, population: float) -> float:
    """Maximum absolute deviation of the total population from N."""
    return float(np.max(np.abs(trajectory.sum(axis=1) - population)))


def derive_susceptible(config: dict, other_keys) -> int | None:
    """Compute S0 = N - sum(other initial compartments) when S0 is not given."""
    try:
        return int(config["N"]) - sum(int(config[key]) for key in other_keys)
    except (KeyError, TypeError, ValueError):
        return None
