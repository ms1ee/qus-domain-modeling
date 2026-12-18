"""Fixed-step Runge-Kutta integration for autonomous compartment models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of sub-steps per day for step size ``dt`` (in days).

    ``dt`` must lie in (0, 1] and its reciprocal must be an integer
    (for example 1, 0.5 or 0.1).
    """
    try:
        dt = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError("dt must be a number") from exc
    if not 0.0 < dt <= 1.0:
        raise ValueError("dt must lie in the interval (0, 1]")
    steps = int(round(1.0 / dt))
    if abs(1.0 / dt - steps) > 1e-9:
        raise ValueError("1/dt must be an integer (e.g. dt = 1, 0.5, 0.1)")
    return steps


def rk4_step(rhs, y, h):
    """Advance the state ``y`` by one classical fourth-order Runge-Kutta step."""
    k1 = rhs(y)
    k2 = rhs(y + 0.5 * h * k1)
    k3 = rhs(y + 0.5 * h * k2)
    k4 = rhs(y + h * k3)
    return y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def integrate_daily(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(y)`` and sample the state once per day.

    Returns an array of shape (days + 1, n_states); row d is the state on day d.
    Negative values produced by the scheme are clipped to zero.
    """
    if int(days) < 1:
        raise ValueError("days must be at least 1")
    steps = steps_per_day(dt)
    h = 1.0 / steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size))
    out[0] = y
    for day in range(1, int(days) + 1):
        for _ in range(steps):
            y = np.maximum(rk4_step(rhs, y, h), 0.0)
        out[day] = y
    return out
