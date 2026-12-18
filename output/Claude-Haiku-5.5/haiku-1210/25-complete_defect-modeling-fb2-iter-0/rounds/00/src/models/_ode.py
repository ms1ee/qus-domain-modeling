"""Shared numerical helpers for the compartmental ODE models."""

import numpy as np
from scipy.integrate import odeint

from validation import check_positive_int, check_time_step


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the user ``config``.

    Args:
        defaults: Dictionary of default values.
        config: ``None`` or a dictionary of overrides.

    Raises:
        ValueError: If ``config`` is neither ``None`` nor a dictionary.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def steps_per_day(dt):
    """Return the number of integration sub-steps in one day for step ``dt``."""
    dt = check_time_step(dt)
    return max(1, int(round(1.0 / dt)))


def integrate_daily(rhs, y0, days, dt):
    """Integrate an ODE system and sample the solution once per day.

    Args:
        rhs: Callable ``rhs(y, t)`` returning the derivatives (odeint convention).
        y0: Initial state vector.
        days: Number of simulated days (positive integer).
        dt: Integration step in days (0 < dt <= 1).

    Returns:
        numpy.ndarray: Array of shape ``(days + 1, len(y0))`` holding the
        state at day 0, 1, ..., days. Negative round-off values are clipped.

    Raises:
        RuntimeError: If the integrator fails or produces non-finite values.
    """
    days = check_positive_int("days", days)
    n_sub = steps_per_day(dt)
    grid = np.linspace(0.0, float(days), days * n_sub + 1)
    initial = np.asarray(y0, dtype=float)
    try:
        solution = odeint(rhs, initial, grid)
    except Exception as exc:  # odeint may raise several exception types
        raise RuntimeError(f"ODE integration failed: {exc}") from exc
    if not np.all(np.isfinite(solution)):
        raise RuntimeError("ODE integration produced non-finite values")
    return np.clip(solution[::n_sub], 0.0, None)
