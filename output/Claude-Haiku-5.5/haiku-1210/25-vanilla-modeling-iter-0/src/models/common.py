"""Shared numerical helpers for the compartment models.

Provides a fixed-step fourth-order Runge-Kutta integrator sampled once per day,
a configuration merge helper, and a division-safe basic reproduction number.
"""

from __future__ import annotations

import logging
from typing import Callable, Mapping, Optional

import numpy as np

logger = logging.getLogger(__name__)


def merge_config(defaults: Mapping, config: Optional[Mapping]) -> dict:
    """Return a new dictionary with ``config`` values overriding ``defaults``.

    Args:
        defaults: Default parameter mapping.
        config: User supplied mapping or None.

    Returns:
        A merged dictionary (the inputs are not modified).

    Raises:
        TypeError: If ``config`` is neither None nor a mapping.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise TypeError("config must be a mapping or None")
    merged.update(config)
    return merged


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per simulated day for a step ``dt``.

    Args:
        dt: Time step in days (must be positive).

    Returns:
        ``round(1/dt)`` clipped to at least one.

    Raises:
        ValueError: If ``dt`` is not positive.
    """
    if dt is None or float(dt) <= 0:
        raise ValueError(f"time step dt must be positive, got {dt}")
    return max(1, int(round(1.0 / float(dt))))


def integrate_rk4(deriv: Callable[[np.ndarray], np.ndarray],
                  y0,
                  days: int,
                  dt: float) -> np.ndarray:
    """Integrate ``dy/dt = deriv(y)`` with fixed-step RK4.

    The state is sampled at every integer day from day 0 to day ``days``.
    Negative values produced by numerical error are clipped to zero.

    Args:
        deriv: Function returning the derivative vector for a state vector.
        y0: Initial state vector.
        days: Number of simulated days.
        dt: Sub-step size in days; the actual step is ``1/round(1/dt)``.

    Returns:
        Array of shape ``(days + 1, len(y0))``.
    """
    days = int(days)
    state = np.asarray(y0, dtype=float).copy()
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    out = np.empty((days + 1, state.size), dtype=float)
    out[0] = state
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(state)
            k2 = deriv(state + 0.5 * h * k1)
            k3 = deriv(state + 0.5 * h * k2)
            k4 = deriv(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.maximum(state, 0.0)
        out[day + 1] = state
    return out


def basic_reproduction_number(numerator: float, denominator: float) -> float:
    """Compute a reproduction number ``numerator / denominator`` safely.

    Args:
        numerator: For example ``beta`` (SIR) or ``beta * r`` (SEIR).
        denominator: For example ``gamma``.

    Returns:
        The ratio, or ``float('inf')`` when the denominator is zero (no
        recovery means the reproduction number is unbounded). A warning is
        logged in that case.
    """
    if float(denominator) == 0.0:
        logger.warning("Denominator is zero; basic reproduction number set to infinity")
        return float("inf")
    return float(numerator) / float(denominator)
