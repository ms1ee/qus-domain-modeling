"""Susceptible-Infectious (SI) model (PRD section 2.1)."""

import numpy as np

from models.base import (check_time_grid, integrate_rk4, merge_config,
                         require_non_negative, require_population_balance,
                         require_positive, require_positive_int)

# PRD parameters: N=10000, beta=0.01, r=10, S[0]=9999, I[0]=1, 200 days.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model with incidence beta * r * S * I / N.

    dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.model_name = "SI"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.r = require_positive("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        require_population_balance(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.steps_per_day = check_time_grid(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        incidence = self.beta * self.r * s * i / self.N
        return np.array([-incidence, incidence])

    def run_simulation(self):
        """Run the simulation and return {"S": array, "I": array}, one value per day."""
        initial = np.array([self.S0, self.I0], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
