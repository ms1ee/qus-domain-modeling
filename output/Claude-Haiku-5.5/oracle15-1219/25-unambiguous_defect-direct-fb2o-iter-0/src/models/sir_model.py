"""Classic SIR (Susceptible-Infectious-Recovered) model."""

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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with frequency-dependent transmission beta*S*I/N.

    The config key ``R0`` is the initial number of recovered individuals.
    The basic reproduction number is available from
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.gamma = require_positive("recovery rate gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0_init = require_non_negative("R0 (initial recovered)", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0_init
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.R0_init},
        )

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return self.beta / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        return np.array([-infection, infection - self.gamma * I, self.gamma * I])

    def run_simulation(self):
        """Integrate the model and return daily S, I and R arrays."""
        out = rk4_integrate(
            self._deriv, [self.S0, self.I0, self.R0_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
            "R": out[:, 2].copy(),
        }
