"""Fixed-step fourth-order Runge-Kutta integrator sampled at integer days."""

import numpy as np


def steps_per_day(dt):
    """Number of RK4 steps per day so that the step size is at most ``dt``.

    The step size is 1/k days with k = ceil(1/dt), which guarantees that the
    integer-day samples are exact.
    """
    if dt <= 0:
        raise ValueError(f"Incorrect time step dt={dt}: must be greater than 0")
    return max(1, int(np.ceil(1.0 / dt - 1e-9)))


def rk4_daily(rhs, y0, days, dt=1.0, clip_negative=True):
    """Integrate dy/dt = rhs(t, y) over ``days`` days.

    Parameters
    ----------
    rhs : callable
        Right-hand side f(t, y) returning a sequence of derivatives.
    y0 : array-like
        Initial state.
    days : int
        Number of days to simulate.
    dt : float
        Requested time step in days.
    clip_negative : bool
        If True, compartments are clipped at zero after every step (population
        counts cannot be negative).

    Returns
    -------
    numpy.ndarray of shape (days + 1, n_states); row k is the state on day k.
    """
    days = int(days)
    if days <= 0:
        raise ValueError(f"Incorrect time parameter days={days}: must be positive")
    k = steps_per_day(dt)
    h = 1.0 / k
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(1, days + 1):
        for _ in range(k):
            k1 = np.asarray(rhs(t, y), dtype=float)
            k2 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
            k3 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
            k4 = np.asarray(rhs(t + h, y + h * k3), dtype=float)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if clip_negative:
                y = np.maximum(y, 0.0)
            t += h
        out[day] = y
    return out
