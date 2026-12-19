"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from .utils import (check_initial_total, require_non_negative, require_positive,
                    resolve_time_grid, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with mass-action transmission.

    dS/dt = -beta*S*(I + eps*E)/N
    dE/dt = beta*S*(I + eps*E)/N - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
    eps (exposed_infectiousness) is 0 for the standard model, i.e. latent
    individuals do not transmit.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        self.eps = require_non_negative("exposed_infectiousness", cfg["exposed_infectiousness"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        check_initial_total(self.N, {"S0": self.S0, "E0": self.E0,
                                     "I0": self.I0, "R0": self.R0})
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])
        self.R0_basic = self.beta / self.gamma

    def _rhs(self, t, y):
        S, E, I, _ = y
        new_infections = self.beta * S * (I + self.eps * E) / self.N
        return np.array([-new_infections,
                         new_infections - self.sigma * E,
                         self.sigma * E - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self):
        """Return S, E, I, R and time arrays plus the basic reproduction number."""
        traj = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.steps_per_day)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
