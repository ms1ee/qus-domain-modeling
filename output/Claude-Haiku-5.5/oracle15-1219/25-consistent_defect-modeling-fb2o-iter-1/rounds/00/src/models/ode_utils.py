"""Numerical helpers for integrating compartment ODE systems."""

from __future__ import annotations

from typing import Callable, Sequence

import numpy as np
from scipy.integrate import solve_ivp


def integrate_daily(
    rhs: Callable[[float, np.ndarray], Sequence[float]],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system and sample the solution once per day.

    Parameters
    ----------
    rhs : callable
        Right-hand side ``rhs(t, y)`` returning the derivatives.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days; the output has ``days + 1`` rows.
    dt : float
        Maximum internal integration step in days.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)``; negative round-off is clipped.
    """
    days = int(days)
    t_eval = np.arange(days + 1, dtype=float)
    solution = solve_ivp(
        rhs,
        (0.0, float(days)),
        np.asarray(y0, dtype=float),
        t_eval=t_eval,
        method="LSODA",
        max_step=float(dt),
        rtol=1e-8,
        atol=1e-10,
    )
    if not solution.success:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y.T, 0.0, None)
