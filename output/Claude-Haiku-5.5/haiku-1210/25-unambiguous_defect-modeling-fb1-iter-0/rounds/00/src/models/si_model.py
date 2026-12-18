"""SI (Susceptible-Infectious) model."""

import numpy as np

from models.base import CompartmentalModel, integrate_daily, merge_config
from validation import require_non_negative, require_positive, require_positive_int

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(CompartmentalModel):
    """Susceptible-Infectious model: dS/dt = -k S I / N, dI/dt = k S I / N with k = beta * r."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        days = require_positive_int("days", cfg["days"])
        dt = require_positive("dt", cfg["dt"])
        super().__init__("SI", "SI", dt, days)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        if self.S0 + self.I0 > self.N + 1e-9:
            raise ValueError(f"S0 + I0 ({self.S0 + self.I0}) exceeds N ({self.N})")
        self.dt = dt
        self.days = days
        self.infection_coefficient = self.beta * self.r / self.N

    def run_simulation(self):
        """Run the simulation and return {"S": array, "I": array} with days+1 entries."""
        k = self.infection_coefficient

        def rhs(y):
            new_infections = k * y[0] * y[1]
            return np.array([-new_infections, new_infections])

        out = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
