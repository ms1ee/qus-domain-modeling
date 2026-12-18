"""Shared numerical helpers for the ODE-based epidemic models."""

import math

import numpy as np
from scipy.integrate import solve_ivp


def validate_time_settings(days, dt):
    """Raise ValueError when the simulation horizon or the time step is invalid."""
    if isinstance(days, bool) or not float(days).is_integer() or days < 1:
        raise ValueError(f"days must be a positive integer, got {days!r}")
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError(f"dt must be a positive finite number, got {dt!r}")


def integrate_ode(rhs, y0, days, dt=1.0, method="LSODA"):
    """Integrate an ODE system from day 0 to `days`, sampled once per day.

    Returns an array of shape (n_states, days + 1). `dt` bounds the solver step.
    """
    validate_time_settings(days, dt)
    days = int(days)
    t_eval = np.arange(days + 1, dtype=float)
    sol = solve_ivp(rhs, (0.0, float(days)), np.asarray(y0, dtype=float),
                    method=method, t_eval=t_eval, max_step=float(dt),
                    rtol=1e-8, atol=1e-10)
    if not sol.success:
        raise RuntimeError(f"ODE solver failed: {sol.message}")
    return sol.y
