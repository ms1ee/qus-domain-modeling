"""Susceptible-Infectious (SI) model.

Dynamics (population counts):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.numerics import (check_population_sum, merge_config, require_days,
                             require_dt, require_nonnegative, require_positive,
                             rk4_integrate)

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
    """Deterministic SI model with a daily output grid."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(require_positive("N", cfg["N"]))
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(self.N, {"S0": self.S0, "I0": self.I0})
        self.contact_transmission = self.beta * self.r

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.contact_transmission * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate from day 0 to ``days``; returns arrays S and I."""
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
