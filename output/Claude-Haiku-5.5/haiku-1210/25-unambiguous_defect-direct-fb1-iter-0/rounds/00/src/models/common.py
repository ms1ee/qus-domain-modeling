"""Shared helpers for the compartmental models: config merging and integration.

The ODE models are integrated with a fixed-step fourth-order Runge-Kutta
scheme. Results are sampled once per day, so ``dt`` must divide one day
into an integer number of sub-steps (``dt`` in (0, 1]).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from validation import check_number, check_positive_int


def merge_config(defaults: Mapping[str, Any], config):
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def time_step_count(dt):
    """Return the number of integration sub-steps per day for time step dt.

    Raises ValueError when dt is not a positive number or exceeds one day.
    """
    step = check_number("dt", dt, minimum=0, strict_min=True)
    if step > 1.0 + 1e-12:
        raise ValueError(
            f"dt must not exceed 1 day because outputs are daily, got {step}")
    return max(1, int(round(1.0 / step)))


def integrate_ode(rhs: Callable[[np.ndarray], np.ndarray], y0, days, dt=1.0):
    """Integrate ``dy/dt = rhs(y)`` and return states at each whole day.

    Returns an array of shape (days + 1, len(y0)); row 0 is the initial state.
    Negative values produced by numerical error are clipped to zero.
    """
    n_days = check_positive_int("days", days)
    per_day = time_step_count(dt)
    h = 1.0 / per_day
    y = np.asarray(y0, dtype=float).copy()
    traj = np.empty((n_days + 1, y.size), dtype=float)
    traj[0] = y
    for day in range(1, n_days + 1):
        for _ in range(per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        traj[day] = y
    if not np.all(np.isfinite(traj)):
        raise ValueError(
            "numerical integration produced non-finite values; "
            "check the model parameters")
    return traj
