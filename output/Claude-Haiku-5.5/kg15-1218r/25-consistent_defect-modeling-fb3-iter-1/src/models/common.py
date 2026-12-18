"""Shared numerical helpers for the compartmental models."""

import logging

import numpy as np

logger = logging.getLogger(__name__)


def simulation_steps(days, dt):
    """Number of fixed integration steps needed to cover ``days`` with step ``dt``."""
    return max(1, int(round(float(days) / float(dt))))


def integrate_rk4(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) with a fixed-step classical Runge-Kutta scheme.

    Compartment values are clipped at zero after every step so that
    round-off can never produce negative populations.

    Returns
    -------
    trajectory : ndarray of shape (steps + 1, n_compartments)
    steps : int, number of integration steps actually used
    """
    steps = simulation_steps(days, dt)
    h = float(days) / steps
    y = np.asarray(y0, dtype=float)
    trajectory = np.empty((steps + 1, y.size))
    trajectory[0] = y
    for k in range(steps):
        k1 = rhs(y)
        k2 = rhs(y + 0.5 * h * k1)
        k3 = rhs(y + 0.5 * h * k2)
        k4 = rhs(y + h * k3)
        y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
        trajectory[k + 1] = y
    return trajectory, steps


def sample_daily(trajectory, days, steps):
    """Pick the trajectory values at integer days 0..days (one value per day)."""
    indices = np.rint(np.arange(int(days) + 1) * steps / float(days)).astype(int)
    indices = np.clip(indices, 0, steps)
    return trajectory[indices]


def basic_reproduction_number(numerator, gamma):
    """Return numerator / gamma with explicit error prompts for invalid rates.

    - gamma == 0: R0 = beta / gamma is undefined (division by zero); a clear
      ValueError is raised instead of letting the program crash.
    - gamma < 0 or numerator < 0: not a valid rate, ValueError is raised.
    """
    if gamma == 0:
        raise ValueError("boundary condition gamma=0: basic reproduction number R0 = beta/gamma "
                         "is undefined (division by zero); recovery rate gamma must be positive")
    if gamma < 0:
        raise ValueError(f"negative recovery rate gamma={gamma}: cannot compute R0")
    if numerator < 0:
        raise ValueError(f"negative transmission rate beta={numerator}: cannot compute R0")
    return numerator / gamma
