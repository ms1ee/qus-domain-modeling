"""Susceptible-Infectious (SI) model.

Transmission follows dS/dt = -r*beta*S*I/N and dI/dt = +r*beta*S*I/N, where
beta is the per-contact transmission probability and r the contact rate.
"""

import numpy as np

from models.ode_solver import integrate
from validation import (check_population_sum, require_non_negative,
                        require_positive, require_positive_int)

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
    """SI epidemic model integrated with an RK4 solver."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = require_non_negative("S0", self.N - self.I0)
        check_population_sum(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.result = None

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.r * self.beta * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the simulation and return {"S": array, "I": array}.

        Each array has ``days + 1`` values, one per day from day 0 onward.
        """
        y = integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": y[:, 0].copy(), "I": y[:, 1].copy()}
        return {"S": self.result["S"].copy(), "I": self.result["I"].copy()}
