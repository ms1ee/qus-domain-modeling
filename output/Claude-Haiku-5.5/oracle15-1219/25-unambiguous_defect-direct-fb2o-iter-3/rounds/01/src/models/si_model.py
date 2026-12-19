"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.common import (check_population, integrate_rk4,
                           require_nonnegative, require_positive,
                           validate_time_settings)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,       # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with contact-based transmission.

    dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = require_nonnegative("S0", s0)
        check_population(self.N, {"S": self.S0, "I": self.I0})
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def run_simulation(self):
        """Integrate the model and return arrays "S" and "I" (days+1 values)."""
        coefficient = self.beta * self.r / self.N

        def derivative(y):
            s, i = y
            flow = coefficient * s * i
            return np.array([-flow, flow])

        trajectory = integrate_rk4(derivative, [self.S0, self.I0],
                                   self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
