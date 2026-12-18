"""Fixed-step fourth-order Runge-Kutta integrator for compartment models."""

import numpy as np

from validation import require_positive, require_positive_int


def steps_per_day(dt):
    """Return the number of integration sub-steps used for one simulated day."""
    step = require_positive("dt", dt)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {dt!r}")
    return max(1, int(round(1.0 / step)))


def integrate(rhs, y0, days, dt=0.1):
    """Integrate dy/dt = rhs(y) and return the state at every whole day.

    Returns an array of shape (days + 1, len(y0)); row k is the state at
    day k. Tiny negative values caused by round-off are clipped to zero.
    """
    n_days = require_positive_int("days", days)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.asarray(y0, dtype=float).copy()
    if y.ndim != 1:
        raise ValueError("initial state must be one-dimensional")
    if not np.all(np.isfinite(y)) or np.any(y < 0):
        raise ValueError("initial state must be finite and non-negative")
    out = np.empty((n_days + 1, y.size))
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day] = y
    return out
