"""Susceptible-Infectious (SI) epidemic model."""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step, integrate_daily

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    beta is the transmission probability per contact and r the contact rate.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(self.N, S=self.S0, I=self.I0)

    def _rhs(self, t, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays (day 0 to days)."""
        y = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
