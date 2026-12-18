"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.common import rk4_integrate
from validation import (
    require_days,
    require_finite,
    require_nonnegative,
    require_population_balance,
    require_positive,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model with mass-action incidence beta*S*I/N and recovery gamma*I.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        gamma = require_finite("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError(
                "recovery rate gamma must be greater than zero "
                "(a zero recovery rate makes R0 = beta/gamma undefined)"
            )
        self.gamma = require_positive("gamma", gamma)
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.initial_recovered = require_nonnegative("R0", cfg["R0"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        require_population_balance(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return ``{"S", "I", "R"}`` arrays (days + 1 values)."""

        def deriv(y):
            S, I, _R = y
            new_infections = self.beta * S * I / self.N
            return np.array([-new_infections,
                             new_infections - self.gamma * I,
                             self.gamma * I])

        y0 = [self.S0, self.I0, self.initial_recovered]
        out = rk4_integrate(deriv, y0, self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
