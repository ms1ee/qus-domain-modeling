"""Susceptible-Infectious (SI) model."""

import numpy as np

from .utils import (check_initial_total, require_non_negative, require_positive,
                    resolve_time_grid, rk4_integrate)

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
    """SI model: dS/dt = -r*beta*S*I/N, dI/dt = r*beta*S*I/N.

    beta is the per-contact transmission probability and r the contact rate.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        check_initial_total(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])

    def _rhs(self, t, y):
        S, I = y
        new_infections = self.r * self.beta * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Return {"S": array, "I": array}, one value per day from day 0 to days."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.steps_per_day)
        return {"S": traj[:, 0], "I": traj[:, 1]}
