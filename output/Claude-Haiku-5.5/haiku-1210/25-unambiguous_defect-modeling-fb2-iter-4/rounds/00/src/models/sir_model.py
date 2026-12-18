"""Classic SIR (susceptible-infectious-recovered) epidemic model."""

import numpy as np

from .numerics import (merge_config, require_days, require_non_negative,
                       require_positive, rk4_integrate)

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
    """SIR model with frequency-dependent transmission beta * S * I / N.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number beta / gamma is stored in
    ``basic_reproduction_number``.

    Invalid parameters (negative beta, zero or negative gamma, ...) raise
    ValueError with a descriptive message.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta (transmission rate)", cfg["beta"])
        self.gamma = require_positive(
            "gamma (recovery rate; zero makes R0 undefined)", cfg["gamma"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if self.S0 + self.I0 + self.initial_recovered > self.N:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.days = require_days(cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        return np.array([-infection, infection - self.gamma * i, self.gamma * i])

    def run_simulation(self):
        """Simulate the model.

        Returns
        -------
        dict
            "S", "I", "R": daily arrays from day 0 to ``days``; "time": day numbers.
        """
        y0 = [self.S0, self.I0, self.initial_recovered]
        states = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {
            "S": states[:, 0],
            "I": states[:, 1],
            "R": states[:, 2],
            "time": np.arange(self.days + 1, dtype=float),
        }
