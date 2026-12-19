"""Shared numerical helpers for the compartmental models."""

import numpy as np


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with the user ``config``.

    Raises ValueError if ``config`` is neither None nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def rk4_integrate(deriv, y0, days, dt):
    """Integrate dy/dt = deriv(t, y) with the classical RK4 scheme.

    Returns an array of shape (days + 1, len(y0)) holding the state at the
    integer days 0..days. ``dt`` is the step length in days; each day is
    split into round(1/dt) equal RK4 sub-steps.
    """
    state = np.asarray(y0, dtype=float).copy()
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    out = np.empty((days + 1, state.size), dtype=float)
    out[0] = state
    t = 0.0
    for day in range(days):
        for _ in range(steps_per_day):
            k1 = deriv(t, state)
            k2 = deriv(t + 0.5 * h, state + 0.5 * h * k1)
            k3 = deriv(t + 0.5 * h, state + 0.5 * h * k2)
            k4 = deriv(t + h, state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            t += h
        if not np.all(np.isfinite(state)):
            raise RuntimeError(
                f"non-finite state at day {day + 1}; reduce dt")
        out[day + 1] = state
    return out
