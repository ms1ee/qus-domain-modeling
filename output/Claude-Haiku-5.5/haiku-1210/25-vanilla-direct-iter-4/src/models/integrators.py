"""Fixed-step Runge-Kutta 4 integrator shared by the compartmental models."""
import numpy as np


def rk4_integrate(derivative, y0, days, steps_per_day):
    """Integrate ``dy/dt = derivative(y)`` and sample the state once per day.

    Parameters
    ----------
    derivative : callable
        Function mapping a state vector to its time derivative.
    y0 : array-like
        Initial state.
    days : int
        Number of simulated days.
    steps_per_day : int
        Number of RK4 steps per day (step size = 1 / steps_per_day).

    Returns
    -------
    numpy.ndarray
        Array of shape (days + 1, len(y0)); row k is the state at day k.
        Tiny negative values produced by round-off are clipped to zero.
    """
    step = 1.0 / steps_per_day
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(days):
        for _ in range(steps_per_day):
            k1 = derivative(y)
            k2 = derivative(y + 0.5 * step * k1)
            k3 = derivative(y + 0.5 * step * k2)
            k4 = derivative(y + step * k3)
            y = y + (step / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            y = np.clip(y, 0.0, None)
        out[day + 1] = y
    return out
