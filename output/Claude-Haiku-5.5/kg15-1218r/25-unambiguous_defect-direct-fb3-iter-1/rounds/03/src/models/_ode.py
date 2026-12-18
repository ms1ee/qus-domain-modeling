"""Fixed-step fourth-order Runge-Kutta integrator shared by the compartment models."""
from __future__ import annotations

import numpy as np

from validation import require_days, require_dt


def rk4_integrate(rhs, y0, days, dt=1.0, nonnegative=True):
    """Integrate ``dy/dt = rhs(y)`` from day 0 to day ``days``.

    ``dt`` is the step size in days; it is rounded to an integer number of
    sub-steps per day. The returned array has shape ``(days + 1, n_states)`` and
    row ``k`` holds the state at day ``k``. When ``nonnegative`` is True, state
    values are clipped at zero after each step to keep compartments physical.
    """
    n_days = require_days(days)
    step = require_dt(dt)
    substeps = max(1, int(round(1.0 / step)))
    h = 1.0 / substeps

    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(substeps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        if not np.all(np.isfinite(y)):
            raise ValueError("numerical integration diverged (non-finite state values)")
        out[day] = y
    return out
