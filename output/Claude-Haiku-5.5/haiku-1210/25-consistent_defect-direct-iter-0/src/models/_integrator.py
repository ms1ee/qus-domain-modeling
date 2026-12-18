"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""

import numpy as np


def steps_per_day(dt):
    """Return the number of integration steps per day for step size ``dt``.

    ``dt`` must lie in (0, 1] and its reciprocal must be an integer so that
    results can be recorded exactly once per day.
    """
    if not np.isfinite(dt) or dt <= 0 or dt > 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1, got {dt}")
    spd = int(round(1.0 / dt))
    if abs(spd * dt - 1.0) > 1e-9:
        raise ValueError(f"1/dt must be an integer (dt={dt})")
    return spd


def integrate(rhs, y0, days, dt=1.0, nonnegative=True):
    """Integrate ``dy/dt = rhs(y)`` from day 0 to day ``days``.

    Returns an array of shape ``(days + 1, len(y0))`` holding the state at
    the start of every day. When ``nonnegative`` is True, compartments are
    clipped at zero after each step to avoid tiny negative round-off values.
    """
    spd = steps_per_day(dt)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((int(days) + 1, y.size))
    out[0] = y
    h = float(dt)
    for day in range(1, int(days) + 1):
        for _ in range(spd):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if nonnegative:
                y = np.maximum(y, 0.0)
        out[day] = y
    return out
