"""Shared numerical helpers used by the compartmental models."""

import numpy as np
from scipy.integrate import solve_ivp


def integrate_ode(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(t, y) from day 0 to day ``days``.

    Args:
        rhs: Callable ``rhs(t, y) -> dydt``.
        y0: Initial state vector.
        days: Integer number of simulated days.
        dt: Maximum internal integration step in days.

    Returns:
        numpy array of shape (days + 1, len(y0)); row k holds the state on day k.

    Raises:
        RuntimeError: If the underlying ODE solver fails.
    """
    y0 = np.asarray(y0, dtype=float)
    days = int(days)
    if days == 0:
        return y0.reshape(1, -1)
    t_eval = np.arange(days + 1, dtype=float)
    sol = solve_ivp(
        rhs,
        (0.0, float(days)),
        y0,
        t_eval=t_eval,
        method="RK45",
        max_step=float(dt),
        rtol=1e-8,
        atol=1e-10,
    )
    if not sol.success:
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y.T


def clip_non_negative(array):
    """Clip tiny negative numerical artefacts to zero."""
    return np.clip(np.asarray(array, dtype=float), 0.0, None)


def default_susceptible(total, *others):
    """Return ``total - sum(others)`` or None when the inputs are not numeric."""
    try:
        return total - sum(others)
    except TypeError:
        return None
