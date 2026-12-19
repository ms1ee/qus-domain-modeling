"""Classic SI (Susceptible-Infectious) model."""

import numpy as np

from models.ode_utils import (
    check_population,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        I0 = require_non_negative("I0", cfg["I0"])
        self.I0 = I0
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = self.N - I0
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0})

    def _deriv(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        flow = self.beta * self.r * S * I / self.N
        return np.array([-flow, flow])

    def run_simulation(self):
        """Integrate the model and return daily S and I arrays (day 0 to ``days``)."""
        out = rk4_integrate(self._deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
        }
