"""Fixed-step fourth-order Runge-Kutta integrator shared by the compartment models."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from validation import steps_per_day


def integrate_rk4(deriv: Callable[[np.ndarray], np.ndarray],
                  y0,
                  days: int,
                  dt: float,
                  clip_nonnegative: bool = True) -> np.ndarray:
    """Integrate ``dy/dt = deriv(y)`` from day 0 to day ``days``.

    Parameters
    ----------
    deriv : callable
        Right-hand side returning an array of the same shape as the state.
    y0 : array-like
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Integration step in days; ``1/dt`` must be an integer.
    clip_nonnegative : bool
        If True, compartment values are clipped at zero after every step.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)``; row ``k`` is the state at day ``k``.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if clip_nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical instability: non-finite values in simulation")
    return out
