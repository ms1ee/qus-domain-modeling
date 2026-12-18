"""Shared fixed-grid ODE integration helper used by the compartment models."""

from __future__ import annotations

from typing import Callable, Sequence, Tuple

import numpy as np
from scipy.integrate import odeint


def integrate_ode(
    rhs: Callable,
    y0: Sequence[float],
    days: int,
    dt: float,
    args: Tuple = (),
) -> np.ndarray:
    """Integrate an ODE system from day 0 to day ``days``.

    The solver works on a grid with spacing close to ``dt``; the returned
    values are linearly interpolated onto the integer days 0..days.

    Parameters
    ----------
    rhs : callable
        Right-hand side with signature ``rhs(y, t, *args)``.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days (positive).
    dt : float
        Solver time step in days (0 < dt <= 1).
    args : tuple
        Extra arguments forwarded to ``rhs``.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, n_states); row d is the state at day d.
    """
    if days <= 0:
        raise ValueError("[incorrect_time_parameter] days must be positive")
    if not 0 < dt <= 1:
        raise ValueError("[incorrect_time_parameter] dt must satisfy 0 < dt <= 1")

    y0_arr = np.asarray(y0, dtype=float)
    n_steps = max(1, int(round(days / dt)))
    grid = np.linspace(0.0, float(days), n_steps + 1)
    sol = odeint(rhs, y0_arr, grid, args=tuple(args), rtol=1e-7, atol=1e-7)
    if not np.all(np.isfinite(sol)):
        raise FloatingPointError(
            "numerical integration produced non-finite values; check the parameters"
        )

    daily_times = np.arange(days + 1, dtype=float)
    daily = np.column_stack(
        [np.interp(daily_times, grid, sol[:, j]) for j in range(sol.shape[1])]
    )
    # Compartment counts can never be negative; remove tiny solver undershoot.
    return np.clip(daily, 0.0, None)
