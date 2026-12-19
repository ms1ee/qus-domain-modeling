"""Shared fixed-step Runge-Kutta (RK4) integrator for compartment models."""

import math

import numpy as np


def integrate_daily(deriv, y0, days, dt=0.1):
    """Integrate ``dy/dt = deriv(y)`` and sample the state once per day.

    Parameters
    ----------
    deriv : callable
        Maps a state array to its time derivative array.
    y0 : sequence of float
        Initial state at day 0.
    days : int
        Number of simulated days (>= 0).
    dt : float
        Requested maximum internal step size in days. The actual step is
        ``1 / ceil(1 / dt)`` so that every day is covered by whole steps.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, len(y0))``. Negative values produced by
        numerical round-off are clipped to zero.
    """
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError(f"integration step dt must be positive, got {dt}")
    if int(days) != days or days < 0:
        raise ValueError(f"days must be a non-negative integer, got {days}")
    days = int(days)

    y = np.asarray(y0, dtype=float).copy()
    steps = max(1, int(math.ceil(1.0 / dt - 1e-12)))
    h = 1.0 / steps

    out = np.zeros((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
