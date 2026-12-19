"""Susceptible-Infectious-Recovered (SIR) model."""

import logging

import numpy as np

from models.common import (check_population, integrate_rk4,
                           require_nonnegative, require_positive,
                           validate_time_settings)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,     # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,        # initial recovered count (not the reproduction number)
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The basic reproduction number beta/gamma is exposed as
    ``basic_reproduction_number``. A zero recovery rate is accepted and gives
    an infinite reproduction number; negative rates raise ValueError.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0
        self.S0 = require_nonnegative("S0", s0)
        check_population(self.N, {"S": self.S0, "I": self.I0, "R": self.R0})
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        if self.gamma == 0:
            logger.warning("gamma = 0: no recovery; basic reproduction "
                           "number is infinite")
            self.basic_reproduction_number = float("inf")
        else:
            self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return arrays "S", "I", "R"."""
        coefficient = self.beta / self.N

        def derivative(y):
            s, i, _ = y
            new_infections = coefficient * s * i
            return np.array([-new_infections,
                             new_infections - self.gamma * i,
                             self.gamma * i])

        trajectory = integrate_rk4(derivative,
                                   [self.S0, self.I0, self.R0],
                                   self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
