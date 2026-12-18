"""Susceptible-Infectious (SI) model.

Equations (mass action with contact rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
import numpy as np

from models.integrators import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model with validated configuration."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("transmission rate beta", cfg["beta"])
        self.r = check_non_negative("contact rate r", cfg["r"])
        self.S0 = check_non_negative("initial susceptible S0", cfg["S0"])
        self.I0 = check_non_negative("initial infected I0", cfg["I0"])
        check_initial_conditions(self.N, S0=self.S0, I0=self.I0)
        self.days, self.steps_per_day = check_time_parameters(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Simulate the model and return daily values.

        Returns
        -------
        dict
            "time", "S", "I" numpy arrays with one value per day (day 0..days).
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.steps_per_day)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
