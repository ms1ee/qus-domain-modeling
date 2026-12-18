"""Susceptible-Infectious (SI) model.

Equations (contact rate r, total population N):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_non_negative,
    check_population,
    check_positive,
    check_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI epidemic model integrated with RK4."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = {**DEFAULT_CONFIG, **user}

        self.N = check_positive("Total population N", cfg["N"])
        self.beta = check_non_negative("Transmission rate beta", cfg["beta"])
        self.r = check_non_negative("Contact rate r", cfg["r"])
        self.I0 = check_non_negative("Initial infected I0", cfg["I0"])
        if "S0" in user:
            self.S0 = check_non_negative("Initial susceptible S0", user["S0"])
        else:
            self.S0 = self.N - self.I0
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

        self.config = cfg
        self.time = np.arange(self.days + 1, dtype=float)
        self.result = None

    def _derivatives(self, y):
        """Right-hand side of the SI equations for state y = [S, I]."""
        s_val, i_val = y
        new_infections = self.beta * self.r * s_val * i_val / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S" and "I" (one value per day, day 0 to days).
        """
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.result = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        return self.result
