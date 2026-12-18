"""Susceptible-Infectious (SI) model."""

import numpy as np

from .common import (
    check_non_negative,
    check_population,
    check_positive,
    check_time_parameters,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with incidence beta * r * S * I / N.

    Parameters are read from ``config``; missing keys take PRD defaults.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_population(self.N, S=self.S0, I=self.I0)
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _deriv(self, y):
        """Right-hand side of the SI system."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with numpy arrays "S" and "I", one value per day from day 0 to ``days``.
        """
        out = rk4_integrate(self._deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
