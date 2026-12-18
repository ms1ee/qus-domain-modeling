"""SIR (Susceptible-Infectious-Recovered) model."""

import numpy as np

from models.base import CompartmentalModel, integrate_daily, merge_config
from validation import require_non_negative, require_positive, require_positive_int

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(CompartmentalModel):
    """SIR model with mass-action transmission.

    Attributes:
        R0: initial number of recovered individuals (configuration key "R0").
        basic_reproduction_number: R0 = beta / gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        days = require_positive_int("days", cfg["days"])
        dt = require_positive("dt", cfg["dt"])
        super().__init__("SIR", "SIR", dt, days)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        gamma = require_non_negative("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError("gamma must be positive: a zero recovery rate makes R0 undefined")
        self.gamma = gamma
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        if self.S0 + self.I0 + self.R0 > self.N + 1e-9:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.dt = dt
        self.days = days
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation and return {"S", "I", "R"} arrays with days+1 entries."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y):
            s, i, _ = y
            infection = beta * s * i / population
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        out = integrate_daily(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
