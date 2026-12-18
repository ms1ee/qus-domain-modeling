"""Shared helpers for the compartmental models: config merging and RK4 integration."""
from __future__ import annotations

import numpy as np


def merge_config(defaults: dict, config) -> dict:
    """Return a copy of ``defaults`` updated with the user supplied ``config``."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def default_susceptible(cfg: dict, other_keys) -> float | None:
    """Return N minus the other initial compartments, or None if they are not numeric."""
    try:
        return cfg["N"] - sum(cfg[k] for k in other_keys)
    except (TypeError, KeyError):
        return None


def rk4_integrate(deriv, y0, days, dt) -> np.ndarray:
    """Integrate dy/dt = deriv(t, y) with classical RK4 and sample once per day.

    ``dt`` is the step size in days (0 < dt <= 1). It is rounded so that an integer
    number of equal sub-steps fits into one day. Returns shape (days + 1, len(y0)).
    """
    days = int(days)
    n_sub = max(1, int(round(1.0 / float(dt))))
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    t = 0.0
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(t, y)
            k2 = deriv(t + h / 2.0, y + h / 2.0 * k1)
            k3 = deriv(t + h / 2.0, y + h / 2.0 * k2)
            k4 = deriv(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            t += h
        # Compartments cannot be negative; clip tiny numerical undershoots.
        y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
