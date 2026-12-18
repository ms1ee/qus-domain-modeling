"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.numerics import (
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_population,
    validate_positive,
    validate_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,  # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with contact rate r and transmission rate beta.

    dS/dt = -r * beta * S * I / N
    dI/dt = +r * beta * S * I / N
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = validate_positive("N", cfg["N"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.r = validate_non_negative("r", cfg["r"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.I0
        self.S0 = validate_non_negative("S0", cfg["S0"])
        validate_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.config = cfg

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.r * self.beta * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays (day 0 to days)."""
        arr = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": arr[:, 0].copy(), "I": arr[:, 1].copy()}
