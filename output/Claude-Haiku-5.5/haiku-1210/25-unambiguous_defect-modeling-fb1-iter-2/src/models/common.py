"""Shared fixed-step Runge-Kutta integrator for the deterministic models."""

from __future__ import annotations

from typing import Callable

import numpy as np


def integrate_fixed_step(
    rhs: Callable[[np.ndarray], np.ndarray],
    y0: object,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate dy/dt = rhs(y) with classical RK4 and fixed step.

    The step is 1/round(1/dt) days so that every integer day is hit exactly.
    Values are clipped at zero to keep compartments non-negative.

    Returns an array of shape (days + 1, n) with the state at each whole day.
    """
    steps_per_day = int(round(1.0 / dt))
    if steps_per_day < 1:
        raise ValueError("dt must not exceed one day")
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.zeros((days + 1, y.size))
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        if not np.all(np.isfinite(y)):
            raise ValueError("numerical integration became unstable (non-finite values)")
        out[day] = y
    return out
