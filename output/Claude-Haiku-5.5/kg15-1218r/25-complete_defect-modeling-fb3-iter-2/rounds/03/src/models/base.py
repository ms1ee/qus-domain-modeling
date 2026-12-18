"""Shared base class and numerical helpers for the epidemic models."""

import numpy as np

from validation import to_positive_int, check_dt


class Model:
    """Common attributes shared by all simulation models.

    Attributes:
        name: human readable model name.
        simulationDays: number of simulated days (positive integer).
        timeStep: time step in days (0 < dt <= 1).
    """

    def __init__(self, name, simulationDays, timeStep):
        self.name = str(name)
        self.simulationDays = to_positive_int(simulationDays, "days")
        self.timeStep = check_dt(timeStep)


def resolve_susceptible(total_population, s0, other_initial):
    """Return the initial susceptible count.

    If ``s0`` is None, the value is derived as N minus the other initial
    compartments, so that the initial state always sums to N.
    """
    if s0 is None:
        return float(total_population - sum(other_initial.values()))
    return float(s0)


def integrate_ode(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(t, y)`` with classical fourth-order Runge-Kutta.

    The integration uses a step size close to ``dt`` and returns the state at
    every integer day from day 0 to ``days`` (inclusive).

    Returns:
        ndarray of shape (days + 1, len(y0)).
    """
    y = np.asarray(y0, dtype=float).copy()
    n_steps = max(1, int(round(days / dt)))
    h = float(days) / n_steps
    t_grid = np.linspace(0.0, float(days), n_steps + 1)
    history = np.empty((n_steps + 1, y.size))
    history[0] = y
    t = 0.0
    for k in range(n_steps):
        k1 = np.asarray(deriv(t, y), dtype=float)
        k2 = np.asarray(deriv(t + h / 2.0, y + h / 2.0 * k1), dtype=float)
        k3 = np.asarray(deriv(t + h / 2.0, y + h / 2.0 * k2), dtype=float)
        k4 = np.asarray(deriv(t + h, y + h * k3), dtype=float)
        y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        t += h
        history[k + 1] = y
    if not np.all(np.isfinite(history)):
        raise ValueError("numerical integration produced non-finite values")
    day_grid = np.arange(int(days) + 1, dtype=float)
    return np.column_stack(
        [np.interp(day_grid, t_grid, history[:, j]) for j in range(y.size)]
    )
