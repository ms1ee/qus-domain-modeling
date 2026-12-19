"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from .utils import (check_initial_total, require_non_negative, require_positive,
                    resolve_time_grid, rk4_integrate)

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


class SIRModel:
    """SIR model with mass-action transmission.

    dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
    The config key R0 is the initial recovered count; the basic reproduction
    number beta/gamma is stored in basic_reproduction_number (and R0_basic).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        check_initial_total(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.R0_basic = self.basic_reproduction_number

    def _rhs(self, t, y):
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self):
        """Return {"S", "I", "R"} arrays, one value per day from day 0 to days."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0],
                             self.days, self.steps_per_day)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
