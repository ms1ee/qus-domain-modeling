"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from models.common import (integrate_rk4, require_finite, require_integer,
                           require_non_negative)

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
    """SIR model.

    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I

    Config key ``R0`` is the initial number of recovered individuals. The basic
    reproduction number beta / gamma is stored in the attribute ``R0``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_integer("N", cfg["N"], minimum=1)
        self.beta = require_non_negative("beta", cfg["beta"])
        gamma = require_finite("gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be positive because R0 = beta/gamma "
                f"is undefined otherwise, got {cfg['gamma']!r}")
        self.gamma = gamma
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        self.days = require_integer("days", cfg["days"], minimum=1)
        self.dt = cfg["dt"]
        if self.S0 + self.I0 + self.initial_recovered > self.N:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        # Basic reproduction number R0 = beta / gamma.
        self.R0 = self.beta / self.gamma

    def run_simulation(self):
        """Simulate the model and return daily values.

        Returns:
            dict with "time", "S", "I", "R" numpy arrays (length days + 1) and
            "R0_basic" (float basic reproduction number).
        """
        population = float(self.N)
        beta = self.beta
        gamma = self.gamma

        def rhs(y):
            s, i, _ = y
            new_infections = beta * s * i / population
            recoveries = gamma * i
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        out = integrate_rk4(rhs, [self.S0, self.I0, self.initial_recovered],
                            self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
            "R": out[:, 2].copy(),
            "R0_basic": float(self.R0),
        }
