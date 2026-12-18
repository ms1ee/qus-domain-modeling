"""Shared numerical helpers for the compartmental models."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

import numpy as np

from validation import require_positive


def merge_config(defaults: Dict[str, Any], config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Overlay a user configuration on top of default values."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per day for a time step ``dt`` (in days)."""
    dt_value = require_positive("dt", dt)
    return max(1, int(round(1.0 / dt_value)))


def integrate_euler(
    derivative: Callable[[np.ndarray], np.ndarray],
    y0,
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate dy/dt = f(y) and sample once per day.

    Uses a classical fourth-order Runge-Kutta scheme with sub-steps of size
    1 / round(1 / dt) days. Returns an array of shape (days + 1, len(y0)).
    Compartments are clipped at zero to keep the solution non-negative.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = np.asarray(derivative(y), dtype=float)
            k2 = np.asarray(derivative(y + 0.5 * h * k1), dtype=float)
            k3 = np.asarray(derivative(y + 0.5 * h * k2), dtype=float)
            k4 = np.asarray(derivative(y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values")
    return out
