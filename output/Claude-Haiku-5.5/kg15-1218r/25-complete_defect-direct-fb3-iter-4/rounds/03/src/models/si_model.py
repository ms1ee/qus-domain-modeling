"""Susceptible-Infectious (SI) model with contact rate."""

import numpy as np

from .utils import (
    check_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,   # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -r*beta*S*I/N, dI/dt = r*beta*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.I0
        self.S0 = require_non_negative("S0", s0)
        check_total(self.S0 + self.I0, self.N, "S0+I0")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.r * self.beta * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays with one value per day (day 0..days).
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        self.solution = traj
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
