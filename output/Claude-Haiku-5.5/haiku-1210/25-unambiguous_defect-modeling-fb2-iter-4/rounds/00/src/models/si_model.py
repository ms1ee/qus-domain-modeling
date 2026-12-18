"""Classic SI (susceptible-infectious) epidemic model."""

import numpy as np

from .numerics import (merge_config, require_days, require_non_negative,
                       require_positive, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model with force of infection beta * r * S * I / N.

    Attributes
    ----------
    N, beta, contact_rate, S0, I0, days, dt : model parameters
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.contact_rate = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        if self.S0 + self.I0 > self.N:
            raise ValueError("S0 + I0 must not exceed N")
        self.days = require_days(cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.contact_rate * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Simulate the model.

        Returns
        -------
        dict
            "S", "I": arrays with one value per day from day 0 to ``days``;
            "time": array of day numbers.
        """
        states = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": states[:, 0],
            "I": states[:, 1],
            "time": np.arange(self.days + 1, dtype=float),
        }
