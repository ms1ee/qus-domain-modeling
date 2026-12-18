"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.common import rk4_integrate
from validation import (
    require_days,
    require_nonnegative,
    require_population_balance,
    require_positive,
    require_time_step,
)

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    ``beta`` is the per-contact transmission probability and ``r`` the contact
    rate, so the force of infection is beta * r * I / N.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.contact_rate = self.r
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        require_population_balance(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self):
        """Integrate the model and return ``{"S": array, "I": array}``.

        Each array has ``days + 1`` values, one per day from day 0 to ``days``.
        """

        def deriv(y):
            S, I = y
            new_infections = self.beta * self.contact_rate * S * I / self.N
            return np.array([-new_infections, new_infections])

        out = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
