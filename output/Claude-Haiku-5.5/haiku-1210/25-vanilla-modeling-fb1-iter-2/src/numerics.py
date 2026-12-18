"""Numerical helpers: fixed-step Runge-Kutta integration and daily sampling."""
import numpy as np


def rk4_integrate(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(t, y) from t=0 to t=days with classic RK4.

    Parameters
    ----------
    rhs : callable(t, y) -> array-like
    y0 : array-like of initial state values
    days : float, total integration time
    dt : float, step size

    Returns
    -------
    t_grid : numpy array of shape (n_steps + 1,)
    states : numpy array of shape (n_steps + 1, len(y0))
    """
    y0 = np.asarray(y0, dtype=float)
    if dt <= 0:
        raise ValueError("integration step dt must be positive")
    n_steps = int(round(days / dt))
    if n_steps < 1:
        raise ValueError("integration horizon too short for the given dt")
    states = np.empty((n_steps + 1, y0.size), dtype=float)
    states[0] = y0
    y = y0.copy()
    h = float(dt)
    for k in range(n_steps):
        t = k * h
        k1 = np.asarray(rhs(t, y), dtype=float)
        k2 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
        k3 = np.asarray(rhs(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
        k4 = np.asarray(rhs(t + h, y + h * k3), dtype=float)
        y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        states[k + 1] = y
    t_grid = np.arange(n_steps + 1, dtype=float) * h
    return t_grid, states


def sample_daily(states, dt, days):
    """Pick the state at each integer day 0..days from a fine-step trajectory."""
    n_steps = states.shape[0] - 1
    indices = np.rint(np.arange(int(days) + 1) / dt).astype(int)
    indices = np.minimum(indices, n_steps)
    return states[indices]
