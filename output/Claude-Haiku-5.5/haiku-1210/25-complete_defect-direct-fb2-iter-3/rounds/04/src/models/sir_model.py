"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.ode_solver import integrate
from validation import (check_population_sum, require_non_negative,
                        require_positive, require_positive_int)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model.

    ``R0`` in the configuration is the initial number of recovered
    individuals, not the basic reproduction number. The basic reproduction
    number beta/gamma is available via :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = require_non_negative(
                "S0", self.N - self.I0 - self.R0)
        check_population_sum(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.reproduction_number = self.beta / self.gamma

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return self.reproduction_number

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return {"S", "I", "R"} arrays."""
        y = integrate(self._rhs, [self.S0, self.I0, self.R0],
                      self.days, self.dt)
        return {"S": y[:, 0].copy(), "I": y[:, 1].copy(),
                "R": y[:, 2].copy()}
