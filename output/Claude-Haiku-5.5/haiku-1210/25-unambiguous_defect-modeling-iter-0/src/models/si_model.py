"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from models.common import (integrate_rk4, require_integer, require_non_negative,
                           require_positive)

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
    """SI model with contact-driven transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_integer("N", cfg["N"], minimum=1)
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_integer("days", cfg["days"], minimum=1)
        self.dt = require_positive("dt", cfg["dt"])
        if self.S0 + self.I0 > self.N:
            raise ValueError(f"S0 + I0 ({self.S0 + self.I0}) exceeds N ({self.N})")

    def run_simulation(self):
        """Simulate the model and return daily values.

        Returns:
            dict with "time", "S" and "I" numpy arrays (length days + 1).
        """
        population = float(self.N)
        rate = self.beta * self.r

        def rhs(y):
            s, i = y
            new_infections = rate * s * i / population
            return np.array([-new_infections, new_infections])

        out = integrate_rk4(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
        }
