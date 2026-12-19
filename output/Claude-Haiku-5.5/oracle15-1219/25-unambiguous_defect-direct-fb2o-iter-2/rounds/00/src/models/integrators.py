"""Fixed-step Runge-Kutta (RK4) integrator shared by the compartment models."""

import numpy as np

from validation import require_days, require_time_step


def substeps_per_day(dt):
    """Number of RK4 sub-steps per simulated day for the requested dt."""
    step = require_time_step(dt)
    return int(round(1.0 / step))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(y)`` and sample the state once per day.

    Returns an array of shape (days + 1, len(y0)); row 0 is the initial state.
    Non-negativity is enforced after each step and non-finite states raise
    ValueError so that callers can report unstable parameter choices.
    """
    days = require_days(days)
    n_sub = substeps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if not np.all(np.isfinite(y)):
                raise ValueError(
                    f"numerical instability detected on day {day}; "
                    "check the model parameters"
                )
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


def to_result(out, names):
    """Convert an (days+1, n) trajectory into a dict of named arrays plus time."""
    days = out.shape[0] - 1
    result = {name: out[:, idx].copy() for idx, name in enumerate(names)}
    result["time"] = np.arange(days + 1, dtype=float)
    return result
