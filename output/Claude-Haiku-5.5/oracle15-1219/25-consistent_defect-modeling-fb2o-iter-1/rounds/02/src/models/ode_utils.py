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


def euler_daily(
    rhs: Callable[[float, np.ndarray], Sequence[float]],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Explicit Euler time stepping with step size ``dt`` (in days).

    Each day is split into ``round(1 / dt)`` equal sub-steps when ``dt <= 1``;
    for ``dt > 1`` one step per day is used. The state is recorded at every
    day boundary, so the output has ``days + 1`` rows (day 0 to ``days``).

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)`` with non-negative values.
    """
    days = int(days)
    dt = float(dt)
    steps_per_day = max(1, int(round(1.0 / dt))) if dt <= 1.0 else 1
    step = 1.0 / steps_per_day

    state = np.asarray(y0, dtype=float).copy()
    output = np.empty((days + 1, state.size), dtype=float)
    output[0] = state
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            state = state + step * np.asarray(rhs(0.0, state), dtype=float)
            state = np.clip(state, 0.0, None)
        output[day] = state
    return output
