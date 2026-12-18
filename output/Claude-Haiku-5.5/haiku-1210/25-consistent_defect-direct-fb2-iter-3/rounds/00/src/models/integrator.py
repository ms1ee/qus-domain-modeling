"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""

import numpy as np


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(y) and sample the state once per day.

    Parameters
    ----------
    rhs : callable
        Function mapping a 1-D numpy array to the derivative array.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Step size in days; 1/dt must be an integer.

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state at day k.
    """
    steps_per_day = int(round(1.0 / dt))
    h = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment sizes cannot be negative; clip tiny numerical undershoot.
            y = np.maximum(y, 0.0)
        out[day] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("Numerical instability: non-finite state; reduce dt")
    return out
