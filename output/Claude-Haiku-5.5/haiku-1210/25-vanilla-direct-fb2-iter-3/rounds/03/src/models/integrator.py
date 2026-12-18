"""Fixed-step fourth-order Runge-Kutta integrator shared by the ODE models."""
import numpy as np


def steps_per_day(dt):
    """Return the number of integration sub-steps per day for time step dt.

    dt is the time step in days and must lie in (0, 1].
    """
    dt = float(dt)
    if not (0.0 < dt <= 1.0):
        raise ValueError(f"dt must lie in (0, 1] days, got {dt}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(rhs, y0, days, dt=1.0):
    """Integrate dy/dt = rhs(y) and sample the state once per day.

    Parameters
    ----------
    rhs : callable
        Function returning the derivative vector (numpy array) for state y.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Integration step in days.

    Returns
    -------
    numpy.ndarray of shape (days + 1, len(y0)); row k is the state on day k.
    Non-negativity of compartments is enforced after every step.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    days = int(days)
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(n_sub):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.maximum(y, 0.0)
        out[day + 1] = y
    return out
